import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import type { ReactNode } from 'react';
import { AuthProvider, useAuth } from '@/context/AuthContext';
import { ToastProvider } from '@/context/ToastContext';
import DashboardLayout, { TraceLensLogo } from '@/layouts/DashboardLayout';
import Spinner from '@/components/Spinner';
import Overview from '@/pages/Overview';
import NewAssessment from '@/pages/NewAssessment';
import UsernameIntel from '@/pages/UsernameIntel';
import EmailExposure from '@/pages/EmailExposure';
import DomainIntel from '@/pages/DomainIntel';
import RepositoryExposure from '@/pages/RepositoryExposure';
import DigitalFootprint from '@/pages/DigitalFootprint';
import AttackSurfaceGraph from '@/pages/AttackSurfaceGraph';
import RiskFindings from '@/pages/RiskFindings';
import RemediationCenter from '@/pages/RemediationCenter';
import Monitoring from '@/pages/Monitoring';
import Reports from '@/pages/Reports';
import AuditLogs from '@/pages/AuditLogs';
import Integrations from '@/pages/Integrations';
import SettingsPage from '@/pages/Settings';

/**
 * TraceLens is a local single-user desktop application: there is no login
 * screen. The UI silently signs in against the local server (127.0.0.1) and
 * opens straight onto the dashboard. If the local server is unreachable or
 * has no administrator yet, a small status panel with a retry button is
 * shown instead.
 */
function SessionGate({ children }: { children: ReactNode }) {
  const { token, initializing, autoSessionFailed, retryAutoSession } = useAuth();
  if (initializing) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-bg-base">
        <Spinner size={30} label="Starting TraceLens…" />
      </div>
    );
  }
  if (!token || autoSessionFailed) {
    return (
      <div className="relative flex min-h-screen items-center justify-center bg-bg-base px-4">
        <div className="tl-dotted-map pointer-events-none fixed inset-0" aria-hidden />
        <div className="tl-card relative z-10 w-full max-w-md p-7 text-center">
          <div className="mb-4 flex justify-center">
            <TraceLensLogo size={44} />
          </div>
          <h1 className="text-lg font-semibold text-text-primary">
            Trace<span className="text-accent">Lens</span> could not start its local session
          </h1>
          <p className="mt-2 text-xs leading-relaxed text-text-secondary">
            The TraceLens background service is not reachable right now. It may still be starting
            up, or it was stopped. Launch TraceLens again from the applications menu (or run{' '}
            <span className="font-mono text-text-primary">tracelens</span> in a terminal) and retry.
          </p>
          <button type="button" onClick={retryAutoSession} className="tl-btn-primary mt-5 w-full">
            Retry connection
          </button>
        </div>
      </div>
    );
  }
  return <>{children}</>;
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <ToastProvider>
          <Routes>
            <Route
              element={
                <SessionGate>
                  <DashboardLayout />
                </SessionGate>
              }
            >
              <Route path="/overview" element={<Overview />} />
              <Route path="/assessments/new" element={<NewAssessment />} />
              <Route path="/username" element={<UsernameIntel />} />
              <Route path="/email" element={<EmailExposure />} />
              <Route path="/domain" element={<DomainIntel />} />
              <Route path="/repository" element={<RepositoryExposure />} />
              <Route path="/footprint" element={<DigitalFootprint />} />
              <Route path="/graph" element={<AttackSurfaceGraph />} />
              <Route path="/findings" element={<RiskFindings />} />
              <Route path="/remediation" element={<RemediationCenter />} />
              <Route path="/monitoring" element={<Monitoring />} />
              <Route path="/reports" element={<Reports />} />
              <Route path="/audit" element={<AuditLogs />} />
              <Route path="/integrations" element={<Integrations />} />
              <Route path="/settings" element={<SettingsPage />} />
            </Route>
            <Route path="*" element={<Navigate to="/overview" replace />} />
          </Routes>
        </ToastProvider>
      </AuthProvider>
    </BrowserRouter>
  );
}
