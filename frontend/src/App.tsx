import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AppShell } from '@/components/layout/AppShell';
import { AppProvider, useAppContext } from '@/context/AppContext';
import { AgentsPage } from '@/features/agents/AgentsPage';
import { AiWorkspacePage } from '@/features/ai/AiWorkspacePage';
import { AnalyticsPage } from '@/features/analytics/AnalyticsPage';
import { ApprovalsPage } from '@/features/approvals/ApprovalsPage';
import { LoginPage } from '@/features/auth/LoginPage';
import { RegisterPage } from '@/features/auth/RegisterPage';
import { AutomationPage } from '@/features/automation/AutomationPage';
import { DashboardPage } from '@/features/dashboard/DashboardPage';
import { DataExplorerPage } from '@/features/datasets/DataExplorerPage';
import { DatasetsPage } from '@/features/datasets/DatasetsPage';
import { ForecastingPage } from '@/features/forecasting/ForecastingPage';
import { ReportsPage } from '@/features/reports/ReportsPage';
import { SettingsPage } from '@/features/settings/SettingsPage';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

function ProtectedRoutes() {
  const { user, authLoading } = useAppContext();

  if (authLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-canvas text-sm text-textSecondary">
        Loading Nexora AI workspace…
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  return <AppShell />;
}

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AppProvider>
        <BrowserRouter>
          <Routes>
            {/* Public routes */}
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />

            {/* Authenticated workspace routes (all 13 screens wired) */}
            <Route element={<ProtectedRoutes />}>
              <Route path="/dashboard" element={<DashboardPage />} />
              <Route path="/ai-workspace" element={<AiWorkspacePage />} />
              <Route path="/datasets" element={<DatasetsPage />} />
              <Route path="/datasets/:datasetId/explorer" element={<DataExplorerPage />} />
              <Route path="/analytics" element={<AnalyticsPage />} />
              <Route path="/forecasting" element={<ForecastingPage />} />
              <Route path="/agents" element={<AgentsPage />} />
              <Route path="/automation" element={<AutomationPage />} />
              <Route path="/approvals" element={<ApprovalsPage />} />
              <Route path="/reports" element={<ReportsPage />} />
              <Route path="/settings" element={<SettingsPage />} />
            </Route>

            <Route path="/" element={<Navigate to="/dashboard" replace />} />
            <Route path="*" element={<Navigate to="/dashboard" replace />} />
          </Routes>
        </BrowserRouter>
      </AppProvider>
    </QueryClientProvider>
  );
}

export default App;
