import React, { useState } from 'react';
import { Lock, Shield, UserPlus } from 'lucide-react';
import { useApp } from '../context/AppContext';
import { extractErrorMessage } from '../api/client';
import { ErrorBanner } from '../components/ForensicUI';

const DEMO_ACCOUNTS = [
  { label: 'Investigator', user: 'investigator', pass: 'Investigator!2026' },
  { label: 'Forensic Analyst', user: 'analyst', pass: 'Analyst!2026' },
  { label: 'Legal Reviewer', user: 'legal', pass: 'Legal!2026' },
  { label: 'Administrator', user: 'admin', pass: 'RecallGuard!2026' },
];

export default function LoginPage() {
  const { login, register } = useApp();
  const [mode, setMode] = useState('login');
  const [username, setUsername] = useState('investigator');
  const [password, setPassword] = useState('Investigator!2026');
  const [fullName, setFullName] = useState('');
  const [role, setRole] = useState('Investigator');
  const [badgeId, setBadgeId] = useState('RGF-EXT-01');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      if (mode === 'login') {
        await login(username, password);
      } else {
        await register({ username, password, full_name: fullName, role, badge_id: badgeId });
      }
    } catch (err) {
      setError(extractErrorMessage(err, 'Authentication failed.'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#07050C] px-4 py-10">
      <div className="grid w-full max-w-4xl overflow-hidden rounded-2xl border border-purple-800/60 bg-[#0D0916] shadow-2xl shadow-purple-950/40 lg:grid-cols-5">
        {/* Left Forensic Laboratory Identity Panel */}
        <div className="flex flex-col justify-between border-b border-purple-900/60 bg-gradient-to-br from-[#19102D] via-[#0D0916] to-[#07050C] p-7 lg:col-span-2 lg:border-b-0 lg:border-r">
          <div>
            <div className="mb-5 flex items-center gap-3">
              <div className="flex h-11 w-11 items-center justify-center rounded-xl border border-amber-400/50 bg-gradient-to-br from-purple-600/30 to-amber-500/20 text-amber-300">
                <Shield className="h-6 w-6" />
              </div>
              <div>
                <h1 className="text-lg font-bold tracking-wide text-[#F5F3FF]">RECALLGUARD</h1>
                <p className="text-[11px] font-semibold uppercase tracking-widest text-amber-400">
                  Digital Evidence Lab
                </p>
              </div>
            </div>

            <p className="text-sm font-medium text-[#F5F3FF]">
              Preserve Evidence. Understand Testimony. Strengthen Investigations.
            </p>
            <p className="mt-3 text-xs leading-relaxed text-purple-200/70">
              Fictional Forensic Laboratory Identity: <br />
              <span className="text-amber-200">National Digital Evidence & Testimony Lab (RGF-LAB-01)</span>
            </p>
          </div>

          <div className="mt-6 rounded-xl border border-purple-900/60 bg-[#07050C]/80 p-3.5 text-[11px] text-purple-200/75">
            <div className="mb-2 font-semibold uppercase tracking-wider text-amber-300">
              Quick-Fill Fictional Lab Profiles
            </div>
            <div className="grid grid-cols-2 gap-1.5">
              {DEMO_ACCOUNTS.map((acc) => (
                <button
                  key={acc.user}
                  type="button"
                  onClick={() => {
                    setMode('login');
                    setUsername(acc.user);
                    setPassword(acc.pass);
                  }}
                  className="rounded-md border border-purple-900/60 bg-[#120D1E] px-2 py-1.5 text-left transition hover:border-amber-400/50 hover:text-amber-200"
                >
                  <div className="font-medium text-[#F5F3FF]">{acc.label}</div>
                  <div className="font-mono text-[10px] text-purple-300/60">{acc.user}</div>
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Right Sign-In / Registration Form */}
        <div className="p-7 lg:col-span-3">
          <div className="mb-5 flex items-center justify-between border-b border-purple-900/60 pb-3">
            <h2 className="text-base font-semibold text-[#F5F3FF]">
              {mode === 'login' ? 'Laboratory Access Sign In' : 'Register Laboratory Account'}
            </h2>
            <button
              type="button"
              onClick={() => {
                setError('');
                setMode(mode === 'login' ? 'register' : 'login');
              }}
              className="flex items-center gap-1 text-xs font-medium text-amber-400 hover:text-amber-300"
            >
              <UserPlus className="h-3.5 w-3.5" />
              <span>{mode === 'login' ? 'Create Account' : 'Back to Sign In'}</span>
            </button>
          </div>

          <ErrorBanner message={error} onDismiss={() => setError('')} />

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === 'register' && (
              <>
                <div>
                  <label className="mb-1 block text-xs font-medium text-purple-200">Full Name</label>
                  <input
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Enter your full name"
                    className="w-full rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-sm text-[#F5F3FF] focus:border-amber-400 focus:outline-none"
                  />
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="mb-1 block text-xs font-medium text-purple-200">Role</label>
                    <select
                      value={role}
                      onChange={(e) => setRole(e.target.value)}
                      className="w-full rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-sm text-[#F5F3FF] focus:border-amber-400 focus:outline-none"
                    >
                      <option value="Investigator">Investigator</option>
                      <option value="Forensic Analyst">Forensic Analyst</option>
                      <option value="Legal Reviewer">Legal Reviewer</option>
                      <option value="Administrator">Administrator</option>
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-purple-200">Badge / Lab ID</label>
                    <input
                      value={badgeId}
                      onChange={(e) => setBadgeId(e.target.value)}
                      className="w-full rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-sm text-[#F5F3FF] focus:border-amber-400 focus:outline-none"
                    />
                  </div>
                </div>
              </>
            )}

            <div>
              <label className="mb-1 block text-xs font-medium text-purple-200">Username</label>
              <input
                required
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="w-full rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-sm text-[#F5F3FF] focus:border-amber-400 focus:outline-none"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-purple-200">Password</label>
              <input
                required
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-sm text-[#F5F3FF] focus:border-amber-400 focus:outline-none"
              />
            </div>

            <button
              type="submit"
              disabled={loading}
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-amber-500 px-4 py-2.5 text-sm font-semibold text-[#07050C] transition hover:bg-amber-400 disabled:opacity-60"
            >
              <Lock className="h-4 w-4" />
              <span>{loading ? 'Authenticating...' : mode === 'login' ? 'Sign In to Forensic Workspace' : 'Register & Sign In'}</span>
            </button>
          </form>

          <p className="mt-5 text-[11px] leading-relaxed text-purple-300/60">
            Authorized forensic & academic demonstration environment. All evidence access, integrity checks, and AI analyses are recorded in the system audit log.
          </p>
        </div>
      </div>
    </div>
  );
}
