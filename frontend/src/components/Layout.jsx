import React, { useState } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import {
  AudioLines,
  Bell,
  Briefcase,
  Compass,
  Database,
  FileText,
  FolderLock,
  GitBranch,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquareQuote,
  Scale,
  Search,
  Settings,
  Shield,
  UserCheck,
  Waves,
  X,
} from 'lucide-react';
import { useApp } from '../context/AppContext';

const NAV_ITEMS = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/cases', label: 'Case Management', icon: Briefcase },
  { to: '/evidence', label: 'Evidence Vault', icon: FolderLock },
  { to: '/audio', label: 'Audio Intelligence', icon: AudioLines },
  { to: '/interview-analysis', label: 'Interview Analysis', icon: MessageSquareQuote },
  { to: '/memory-integrity', label: 'Memory Integrity', icon: GitBranch },
  { to: '/voice-intelligence', label: 'Voice Intelligence', icon: Waves },
  { to: '/court-readiness', label: 'CourtReadiness', icon: Scale },
  { to: '/investigation-strategy', label: 'Investigation Strategy', icon: Compass },
  { to: '/reports', label: 'Reports', icon: FileText },
  { to: '/settings', label: 'Settings', icon: Settings },
];

export default function Layout() {
  const {
    user,
    logout,
    cases,
    currentCaseId,
    selectCase,
    health,
    notifications,
    dismissNotification,
    globalSearch,
    setGlobalSearch,
  } = useApp();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const navigate = useNavigate();

  const displayName = user?.full_name?.trim() || user?.username || 'Authenticated User';
  const displayRole = user?.role || '';

  return (
    <div className="flex min-h-screen bg-[#07050C] text-[#F5F3FF]">
      {/* Mobile Sidebar Backdrop */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/75 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Persistent Forensic Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-purple-900/50 bg-[#0D0916] transition-transform lg:static lg:translate-x-0 ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex h-16 items-center justify-between border-b border-purple-900/50 px-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-amber-400/45 bg-gradient-to-br from-purple-700/40 via-purple-900/40 to-amber-500/20 text-amber-300 shadow-sm shadow-purple-950/60">
              <Shield className="h-5 w-5" />
            </div>
            <div>
              <div className="text-sm font-bold tracking-wide text-[#F5F3FF]">RECALLGUARD</div>
              <div className="text-[10px] font-semibold uppercase tracking-widest text-amber-400/90">
                Forensic Lab Suite
              </div>
            </div>
          </div>
          <button
            className="text-purple-300/70 lg:hidden"
            onClick={() => setSidebarOpen(false)}
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/'}
              onClick={() => setSidebarOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3 py-2 text-[13px] font-medium transition-colors ${
                  isActive
                    ? 'border border-amber-400/40 bg-gradient-to-r from-purple-700/30 to-amber-500/10 text-amber-200 shadow-sm shadow-purple-950/50'
                    : 'border border-transparent text-purple-200/70 hover:bg-purple-900/25 hover:text-[#F5F3FF]'
                }`
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-purple-900/50 p-3 text-[11px] text-purple-200/70">
          <div className="flex items-center justify-between">
            <span>Storage Mode</span>
            <span className={health?.mongodb_connected ? 'text-emerald-400' : 'text-amber-400'}>
              {health?.mongodb_connected ? 'MongoDB' : 'Memory Fallback'}
            </span>
          </div>
          <div className="mt-1 flex items-center justify-between">
            <span>External AI (Groq)</span>
            <span className={health?.groq_ready ? 'text-amber-300' : 'text-purple-300'}>
              {health?.groq_ready ? 'Connected' : 'Deterministic Mode'}
            </span>
          </div>
        </div>
      </aside>

      {/* Main Content Shell */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top Navigation Bar */}
        <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-3 border-b border-purple-900/50 bg-[#0D0916]/95 px-4 backdrop-blur-sm lg:px-6">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setSidebarOpen(true)}
              className="rounded-lg border border-purple-900/60 p-1.5 text-purple-200 hover:bg-purple-900/30 lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>

            {/* Current Case Selector */}
            <div className="flex items-center gap-2">
              <span className="hidden text-xs font-medium text-purple-200/70 sm:inline">Active Case:</span>
              <select
                value={currentCaseId}
                onChange={(e) => selectCase(e.target.value)}
                aria-label="Current case selector"
                className="max-w-[230px] rounded-lg border border-purple-800/70 bg-[#191229] px-2.5 py-1.5 text-xs font-medium text-[#F5F3FF] focus:border-amber-400 focus:outline-none sm:max-w-xs"
              >
                {cases.length === 0 ? (
                  <option value="">No cases loaded</option>
                ) : (
                  cases.map((c) => (
                    <option key={c.case_id} value={c.case_id}>
                      {c.case_ref} — {c.title}
                    </option>
                  ))
                )}
              </select>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            {/* Search */}
            <div className="relative hidden md:block">
              <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-purple-300/50" />
              <input
                type="text"
                value={globalSearch}
                onChange={(e) => setGlobalSearch(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && globalSearch.trim()) {
                    navigate('/cases');
                  }
                }}
                placeholder="Search cases / ref..."
                className="w-48 rounded-lg border border-purple-800/70 bg-[#191229] py-1.5 pl-8 pr-3 text-xs text-[#F5F3FF] placeholder-purple-300/40 focus:border-amber-400 focus:outline-none lg:w-60"
              />
            </div>

            {/* Notification Area */}
            <div className="relative">
              <button
                onClick={() => {
                  setNotifOpen((o) => !o);
                  setProfileOpen(false);
                }}
                className="relative rounded-lg border border-purple-900/60 bg-[#191229] p-2 text-purple-200 hover:border-amber-400/50 hover:text-amber-300"
                title="Notifications"
              >
                <Bell className="h-4 w-4" />
                {notifications.length > 0 && (
                  <span className="absolute -right-1 -top-1 flex h-4 w-4 items-center justify-center rounded-full bg-amber-400 text-[10px] font-bold text-[#07050C]">
                    {notifications.length}
                  </span>
                )}
              </button>

              {notifOpen && (
                <div className="absolute right-0 mt-2 w-80 rounded-xl border border-purple-800/70 bg-[#120D1E] p-3 shadow-2xl">
                  <div className="mb-2 flex items-center justify-between border-b border-purple-900/60 pb-2 text-xs font-semibold text-[#F5F3FF]">
                    <span>Laboratory Notifications</span>
                    <span className="text-amber-400">{notifications.length}</span>
                  </div>
                  {notifications.length === 0 ? (
                    <p className="py-4 text-center text-xs text-purple-300/60">No recent alerts.</p>
                  ) : (
                    <div className="max-h-64 space-y-2 overflow-y-auto">
                      {notifications.map((n) => (
                        <div
                          key={n.id}
                          className="flex items-start justify-between gap-2 rounded-lg border border-purple-900/50 bg-[#191229]/80 p-2 text-xs"
                        >
                          <div>
                            <p className={n.type === 'error' ? 'text-rose-300' : n.type === 'success' ? 'text-emerald-300' : 'text-[#F5F3FF]'}>
                              {n.message}
                            </p>
                            <span className="text-[10px] text-purple-300/50">{n.time}</span>
                          </div>
                          <button
                            onClick={() => dismissNotification(n.id)}
                            className="text-purple-300/50 hover:text-amber-300"
                          >
                            <X className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* User Profile Menu */}
            {user && (
              <div className="relative">
                <button
                  onClick={() => {
                    setProfileOpen((o) => !o);
                    setNotifOpen(false);
                  }}
                  aria-label="Authenticated user profile"
                  className="flex items-center gap-2 rounded-lg border border-purple-800/70 bg-[#191229] px-2.5 py-1.5 text-xs hover:border-amber-400/50"
                >
                  <UserCheck className="h-4 w-4 shrink-0 text-amber-400" />
                  <div className="text-left">
                    <div className="font-medium text-[#F5F3FF]">{displayName}</div>
                    <div className="text-[10px] text-purple-300/80">{displayRole}</div>
                  </div>
                </button>

                {profileOpen && (
                  <div className="absolute right-0 mt-2 w-64 rounded-xl border border-purple-800/70 bg-[#120D1E] p-3 shadow-2xl">
                    <div className="border-b border-purple-900/60 pb-2.5">
                      <div className="text-xs font-semibold text-[#F5F3FF]">{displayName}</div>
                      <div className="text-[11px] text-amber-400">
                        {displayRole}{user?.badge_id ? ` • ${user.badge_id}` : ''}
                      </div>
                      {user?.lab_unit && (
                        <div className="mt-0.5 text-[11px] text-purple-200/70">{user.lab_unit}</div>
                      )}
                    </div>
                    <button
                      onClick={() => {
                        setProfileOpen(false);
                        logout();
                      }}
                      className="mt-2.5 flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs font-medium text-rose-300 hover:bg-rose-950/40"
                    >
                      <LogOut className="h-3.5 w-3.5" />
                      <span>Sign Out</span>
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>
        </header>

        {/* System Mode Transparency Banner */}
        {health && !health.mongodb_connected && (
          <div className="flex items-center gap-2 border-b border-amber-400/30 bg-amber-950/25 px-6 py-1.5 text-xs text-amber-200">
            <Database className="h-3.5 w-3.5 shrink-0 text-amber-400" />
            <span>
              <strong>Volatile In-Memory Fallback Active:</strong> Local MongoDB was not detected at{' '}
              <code className="text-amber-100">MONGODB_URI</code>. Data works live in this session and resets on backend restart.
            </span>
          </div>
        )}

        {/* Active Route View */}
        <main className="flex-1 p-4 lg:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
