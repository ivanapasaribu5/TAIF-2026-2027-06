import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query';
import { DashboardLayout } from './layouts/DashboardLayout';
import { LandingPage } from './pages/LandingPage';
import { AdminLoginPage } from './pages/AdminLoginPage';
import { DashboardPage } from './pages/DashboardPage';
import { DatasetsPage } from './pages/DatasetsPage';
import { ExtractionPage } from './pages/ExtractionPage';
import { InspectorPage } from './pages/InspectorPage';
import { FeaturesPage } from './pages/FeaturesPage';
import { KnowledgeGraphPage } from './pages/KnowledgeGraphPage';
import { ClaimsPage } from './pages/ClaimsPage';
import { PatternSheetPage } from './pages/PatternSheetPage';
import { ExperimentsPage } from './pages/ExperimentsPage';
import { ReportsPage } from './pages/ReportsPage';
import { SystemPage } from './pages/SystemPage';
import { api, authStorage } from './services/api';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 5000,
    },
  },
});

function RequireAdmin({ children }: { children: React.ReactNode }) {
  const token = authStorage.getToken();
  const { data, isLoading } = useQuery({
    queryKey: ['auth-me', token],
    queryFn: api.authMe,
    enabled: !!token,
    retry: false,
  });

  if (!token) return <Navigate to="/admin/login" replace />;
  if (isLoading) {
    return (
      <div className="min-h-screen bg-[#F7F8FA] flex items-center justify-center text-sm text-[#788596]">
        Memverifikasi sesi admin...
      </div>
    );
  }
  if (!data?.authenticated) {
    authStorage.clearToken();
    return <Navigate to="/admin/login" replace />;
  }
  return <>{children}</>;
}

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          {/* Public Landing Page (1-to-1 ModulLidi + Ulospedia Showcase) */}
          <Route path="/" element={<LandingPage />} />

          {/* Admin Login */}
          <Route path="/admin/login" element={<AdminLoginPage />} />

          {/* Protected Admin Workspace */}
          <Route
            path="/admin"
            element={
              <RequireAdmin>
                <DashboardLayout />
              </RequireAdmin>
            }
          >
            <Route index element={<DashboardPage />} />
            <Route path="datasets" element={<DatasetsPage />} />
            <Route path="extract" element={<ExtractionPage />} />
            <Route path="inspector" element={<InspectorPage />} />
            <Route path="features" element={<FeaturesPage />} />
            <Route path="knowledge-graph" element={<KnowledgeGraphPage />} />
            <Route path="claims" element={<ClaimsPage />} />
            <Route path="pattern-sheet" element={<PatternSheetPage />} />
            <Route path="experiments" element={<ExperimentsPage />} />
            <Route path="reports" element={<ReportsPage />} />
            <Route path="system" element={<SystemPage />} />
          </Route>

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}

export default App;
