import React from 'react';
import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { DashboardLayout } from './layouts/DashboardLayout';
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

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 5000,
    },
  },
});

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route element={<DashboardLayout />}>
            <Route path="/" element={<DashboardPage />} />
            <Route path="/datasets" element={<DatasetsPage />} />
            <Route path="/extract" element={<ExtractionPage />} />
            <Route path="/inspector" element={<InspectorPage />} />
            <Route path="/features" element={<FeaturesPage />} />
            <Route path="/knowledge-graph" element={<KnowledgeGraphPage />} />
            <Route path="/claims" element={<ClaimsPage />} />
            <Route path="/pattern-sheet" element={<PatternSheetPage />} />
            <Route path="/experiments" element={<ExperimentsPage />} />
            <Route path="/reports" element={<ReportsPage />} />
            <Route path="/system" element={<SystemPage />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}

export default App;
