import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AppProvider, useApp } from './context/AppContext';
import Layout from './components/Layout';
import LoginPage from './pages/LoginPage';
import DashboardPage from './pages/DashboardPage';
import CasesPage from './pages/CasesPage';
import EvidenceVaultPage from './pages/EvidenceVaultPage';
import AudioIntelligencePage from './pages/AudioIntelligencePage';
import InterviewAnalysisPage from './pages/InterviewAnalysisPage';
import MemoryIntegrityPage from './pages/MemoryIntegrityPage';
import VoiceIntelligencePage from './pages/VoiceIntelligencePage';
import CourtReadinessPage from './pages/CourtReadinessPage';
import InvestigationStrategyPage from './pages/InvestigationStrategyPage';
import ReportsPage from './pages/ReportsPage';
import SettingsPage from './pages/SettingsPage';

function AuthenticatedRoutes() {
  const { token } = useApp();
  if (!token) {
    return <LoginPage />;
  }

  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/cases" element={<CasesPage />} />
        <Route path="/evidence" element={<EvidenceVaultPage />} />
        <Route path="/audio" element={<AudioIntelligencePage />} />
        <Route path="/interview-analysis" element={<InterviewAnalysisPage />} />
        <Route path="/memory-integrity" element={<MemoryIntegrityPage />} />
        <Route path="/voice-intelligence" element={<VoiceIntelligencePage />} />
        <Route path="/court-readiness" element={<CourtReadinessPage />} />
        <Route path="/investigation-strategy" element={<InvestigationStrategyPage />} />
        <Route path="/reports" element={<ReportsPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AppProvider>
        <AuthenticatedRoutes />
      </AppProvider>
    </BrowserRouter>
  );
}
