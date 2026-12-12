import React from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  ChevronRight,
  Cpu,
  HelpCircle,
  Info,
  Loader2,
  ShieldAlert,
  Sparkles,
  XCircle,
} from 'lucide-react';

export function PageHeader({ title, description, breadcrumb, actions }) {
  return (
    <div className="mb-6 flex flex-col gap-3 border-b border-purple-900/50 pb-4 lg:flex-row lg:items-center lg:justify-between">
      <div>
        <div className="mb-1 flex items-center gap-1.5 text-xs font-medium text-purple-300/70">
          <span>RecallGuard</span>
          <ChevronRight className="h-3.5 w-3.5 text-purple-500/70" />
          <span className="font-semibold text-amber-400">{breadcrumb || title}</span>
        </div>
        <h1 className="text-xl font-semibold tracking-tight text-[#F5F3FF]">{title}</h1>
        {description && <p className="mt-1 text-sm text-purple-200/70">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2.5">{actions}</div>}
    </div>
  );
}

export function StatusBadge({ status, tone }) {
  const resolvedTone =
    tone ||
    (() => {
      const s = String(status || '').toLowerCase();
      if (s.includes('mismatch') || s.includes('critical') || s.includes('missing') || s.includes('error') || s.includes('contamination')) {
        return 'red';
      }
      if (s.includes('verified') || s.includes('complete') || s.includes('open-ended') || s.includes('consistent') || s.includes('court ready')) {
        return 'green';
      }
      if (s.includes('pending') || s.includes('review') || s.includes('suggestive') || s.includes('leading') || s.includes('fallback') || s.includes('uncertain') || s.includes('demo') || s.includes('deterministic')) {
        return 'amber';
      }
      if (s.includes('groq')) {
        return 'gold';
      }
      return 'purple';
    })();

  const styles = {
    green: 'border-emerald-500/35 bg-emerald-500/10 text-emerald-300',
    amber: 'border-amber-400/35 bg-amber-500/10 text-amber-200',
    gold: 'border-amber-400/50 bg-gradient-to-r from-amber-500/15 to-purple-600/20 text-amber-300',
    red: 'border-rose-500/40 bg-rose-500/10 text-rose-300',
    purple: 'border-purple-500/40 bg-purple-500/15 text-purple-200',
    cyan: 'border-purple-500/40 bg-purple-500/15 text-purple-200',
    slate: 'border-purple-800/60 bg-[#191229] text-purple-200/80',
  };

  return (
    <span className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs font-medium ${styles[resolvedTone] || styles.slate}`}>
      {status}
    </span>
  );
}

export function EngineStatusNotice({ provider, isFallback, fallbackReason }) {
  if (!provider) return null;
  return (
    <div
      className={`mb-3 flex flex-wrap items-center justify-between gap-2 rounded-lg border px-3.5 py-2.5 text-xs ${
        isFallback
          ? 'border-purple-500/40 bg-[#191229] text-purple-100'
          : 'border-amber-400/40 bg-gradient-to-r from-purple-950/60 to-amber-950/25 text-amber-100'
      }`}
    >
      <div className="flex items-center gap-2">
        {isFallback ? (
          <Cpu className="h-4 w-4 shrink-0 text-purple-300" />
        ) : (
          <Sparkles className="h-4 w-4 shrink-0 text-amber-400" />
        )}
        <div>
          <span className="font-semibold">
            {isFallback ? 'Deterministic Fallback Analysis' : 'GroqCloud AI Analysis'}
          </span>
          <span className="mx-1.5 text-purple-400">•</span>
          <span className="text-purple-200/80">{provider}</span>
          {isFallback && fallbackReason && (
            <div className="mt-0.5 text-[11px] text-purple-200/70">{fallbackReason}</div>
          )}
        </div>
      </div>
      <StatusBadge
        status={isFallback ? 'Deterministic Fallback' : 'GroqCloud AI'}
        tone={isFallback ? 'purple' : 'gold'}
      />
    </div>
  );
}

export function DemoBanner({ label = 'DEMO DATA — FICTIONAL SCENARIO' }) {
  return (
    <div className="mb-4 flex items-center gap-2.5 rounded-lg border border-amber-400/40 bg-amber-950/25 px-3.5 py-2 text-xs text-amber-200">
      <AlertTriangle className="h-4 w-4 shrink-0 text-amber-400" />
      <span>
        <strong className="font-semibold">{label}:</strong> Synthetic demonstration records are loaded for this case. Do not treat fictional transcripts as real investigative evidence.
      </span>
    </div>
  );
}

export function ForensicTooltip({ text }) {
  return (
    <span className="group relative inline-flex cursor-help items-center align-middle">
      <HelpCircle className="h-3.5 w-3.5 text-purple-300/70 hover:text-amber-400" />
      <span className="pointer-events-none absolute bottom-full left-1/2 z-50 mb-2 hidden w-64 -translate-x-1/2 rounded-md border border-purple-700/70 bg-[#120D1E] p-2 text-xs font-normal text-[#F5F3FF] shadow-xl group-hover:block">
        {text}
      </span>
    </span>
  );
}

export function LoadingState({ label = 'Processing forensic request...' }) {
  return (
    <div className="flex items-center justify-center gap-3 rounded-xl border border-purple-900/50 bg-[#120D1E]/80 p-8 text-sm text-purple-100">
      <Loader2 className="h-5 w-5 animate-spin text-amber-400" />
      <span>{label}</span>
    </div>
  );
}

export function ErrorBanner({ message, onDismiss }) {
  if (!message) return null;
  return (
    <div className="mb-4 flex items-start justify-between gap-3 rounded-lg border border-rose-500/40 bg-rose-950/30 px-4 py-3 text-sm text-rose-200">
      <div className="flex items-start gap-2.5">
        <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
        <span>{message}</span>
      </div>
      {onDismiss && (
        <button onClick={onDismiss} className="text-xs text-rose-300 underline hover:text-white">
          Dismiss
        </button>
      )}
    </div>
  );
}

export function SuccessBanner({ message, onDismiss }) {
  if (!message) return null;
  return (
    <div className="mb-4 flex items-start justify-between gap-3 rounded-lg border border-emerald-500/40 bg-emerald-950/30 px-4 py-3 text-sm text-emerald-200">
      <div className="flex items-start gap-2.5">
        <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
        <span>{message}</span>
      </div>
      {onDismiss && (
        <button onClick={onDismiss} className="text-xs text-emerald-300 underline hover:text-white">
          Dismiss
        </button>
      )}
    </div>
  );
}

export function EmptyState({ icon: Icon = Info, title, description, action }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-purple-800/60 bg-[#120D1E]/60 p-10 text-center">
      <div className="mb-3 rounded-full border border-amber-400/35 bg-[#191229] p-3 text-amber-400">
        <Icon className="h-6 w-6" />
      </div>
      <h3 className="text-sm font-semibold text-[#F5F3FF]">{title}</h3>
      <p className="mt-1 max-w-md text-xs text-purple-200/70">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ProgressStages({ stages, activeIndex }) {
  if (activeIndex < 0) return null;
  return (
    <div className="mb-4 rounded-xl border border-amber-400/35 bg-[#120D1E] p-4">
      <div className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-amber-400">
        <Loader2 className="h-3.5 w-3.5 animate-spin" />
        <span>Active Forensic Pipeline</span>
      </div>
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
        {stages.map((label, idx) => {
          const done = idx < activeIndex;
          const active = idx === activeIndex;
          return (
            <div
              key={label}
              className={`flex items-center gap-2 rounded-lg border px-2.5 py-1.5 text-xs ${
                done
                  ? 'border-emerald-500/35 bg-emerald-500/10 text-emerald-300'
                  : active
                  ? 'border-amber-400/50 bg-purple-700/25 text-amber-200'
                  : 'border-purple-900/50 bg-[#191229]/60 text-purple-300/50'
              }`}
            >
              {done ? (
                <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
              ) : active ? (
                <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-amber-400" />
              ) : (
                <span className="h-2 w-2 shrink-0 rounded-full bg-purple-700" />
              )}
              <span className="truncate">{label}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function ConfirmModal({ open, title, message, confirmLabel = 'Confirm', danger = false, onConfirm, onCancel }) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-xs">
      <div className="w-full max-w-md rounded-xl border border-purple-700/60 bg-[#120D1E] p-5 shadow-2xl">
        <div className="flex items-start gap-3">
          <ShieldAlert className={`h-5 w-5 shrink-0 ${danger ? 'text-rose-400' : 'text-amber-400'}`} />
          <div>
            <h3 className="text-base font-semibold text-[#F5F3FF]">{title}</h3>
            <p className="mt-1.5 text-sm text-purple-200/75">{message}</p>
          </div>
        </div>
        <div className="mt-5 flex justify-end gap-2.5">
          <button
            onClick={onCancel}
            className="rounded-lg border border-purple-800/70 px-3.5 py-1.5 text-xs font-medium text-purple-200 hover:bg-purple-900/30"
          >
            Cancel
          </button>
          <button
            onClick={onConfirm}
            className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold ${
              danger
                ? 'bg-rose-600 text-white hover:bg-rose-500'
                : 'bg-amber-500 text-[#07050C] hover:bg-amber-400'
            }`}
          >
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}
