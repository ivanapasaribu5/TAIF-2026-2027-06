import React, { Suspense, lazy } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query';
import { LandingPage } from './pages/LandingPage';
import { api, authStorage } from './services/api';

// Route-level code splitting: LandingPage stays lightweight; Admin & Cytoscape load on demand
const DashboardLayout = lazy(() =>
  import('./layouts/DashboardLayout').then((m) => ({ default: m.DashboardLayout }))
);
const AdminLoginPage = lazy(() =>
  import('./pages/AdminLoginPage').then((m) => ({ default: m.AdminLoginPage }))
);
const DashboardPage = lazy(() =>
  import('./pages/DashboardPage').then((m) => ({ default: m.DashboardPage }))
);
const DatasetsPage = lazy(() =>
  import('./pages/DatasetsPage').then((m) => ({ default: m.DatasetsPage }))
);
const ExtractionPage = lazy(() =>
  import('./pages/ExtractionPage').then((m) => ({ default: m.ExtractionPage }))
);
const InspectorPage = lazy(() =>
  import('./pages/InspectorPage').then((m) => ({ default: m.InspectorPage }))
);
const FeaturesPage = lazy(() =>
  import('./pages/FeaturesPage').then((m) => ({ default: m.FeaturesPage }))
);
const KnowledgeGraphPage = lazy(() =>
  import('./pages/KnowledgeGraphPage').then((m) => ({ default: m.KnowledgeGraphPage }))
);
const ClaimsPage = lazy(() =>
  import('./pages/ClaimsPage').then((m) => ({ default: m.ClaimsPage }))
);
const PatternSheetPage = lazy(() =>
  import('./pages/PatternSheetPage').then((m) => ({ default: m.PatternSheetPage }))
);
const ExperimentsPage = lazy(() =>
  import('./pages/ExperimentsPage').then((m) => ({ default: m.ExperimentsPage }))
);
const ReportsPage = lazy(() =>
  import('./pages/ReportsPage').then((m) => ({ default: m.ReportsPage }))
);
const SystemPage = lazy(() =>
  import('./pages/SystemPage').then((m) => ({ default: m.SystemPage }))
);

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 30_000,
      gcTime: 5 * 60_000,
      refetchOnWindowFocus: false,
    },
  },
});

function PageLoader() {
  return (
    <div className="min-h-[40vh] flex items-center justify-center gap-3 text-sm text-[#788596]">
      <div className="w-4 h-4 border-2 border-[#E7EBF0] border-t-[#233B59] rounded-full animate-spin" />
      <span>Memuat halaman...</span>
    </div>
  );
}

function RequireAdmin({ children }: { children: React.ReactNode }) {
  const token = authStorage.getToken();
  const { data, isLoading } = useQuery({
    queryKey: ['auth-me', token],
    queryFn: api.authMe,
    enabled: !!token,
    retry: false,
    staleTime: 5 * 60_000,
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
        <Suspense fallback={<PageLoader />}>
          <Routes>
            {/* Halaman Publik (1-ke-1 ModulLidi + Ulospedia) */}
            <Route path="/" element={<LandingPage />} />

            {/* Login Admin */}
            <Route path="/admin/login" element={<AdminLoginPage />} />

            {/* Panel Admin Terproteksi */}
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
        </Suspense>
      </BrowserRouter>
    </QueryClientProvider>
  );
}

export default App;
