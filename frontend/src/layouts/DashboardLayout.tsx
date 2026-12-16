import React, { useState } from 'react';
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  Activity,
  BarChart3,
  BookOpen,
  Database,
  ExternalLink,
  FileText,
  FlaskConical,
  LayoutDashboard,
  LogOut,
  Menu,
  Network,
  ScanSearch,
  Settings,
  SlidersHorizontal,
  Upload,
  X,
} from 'lucide-react';
import { api, authStorage } from '../services/api';

const NAV_GROUPS = [
  {
    label: 'Ringkasan & Data',
    items: [
      { to: '/admin', label: 'Dashboard Overview', icon: LayoutDashboard },
      { to: '/admin/datasets', label: 'Dataset & Desain', icon: Database },
      { to: '/admin/extract', label: 'Image Extraction', icon: Upload },
    ],
  },
  {
    label: 'Analisis Visual',
    items: [
      { to: '/admin/inspector', label: 'Image Inspector', icon: ScanSearch },
      { to: '/admin/features', label: 'Feature Analysis', icon: SlidersHorizontal },
    ],
  },
  {
    label: 'Pengetahuan & Output',
    items: [
      { to: '/admin/knowledge-graph', label: 'Knowledge Graph', icon: Network },
      { to: '/admin/claims', label: 'Cultural Claims', icon: BookOpen },
      { to: '/admin/pattern-sheet', label: 'Pattern Sheet', icon: FileText },
    ],
  },
  {
    label: 'Evaluasi & Sistem',
    items: [
      { to: '/admin/experiments', label: 'Experiment E1–E6', icon: FlaskConical },
      { to: '/admin/reports', label: 'Evaluation & Reports', icon: BarChart3 },
      { to: '/admin/system', label: 'Configuration & System', icon: Settings },
    ],
  },
];

const ROUTE_TITLES: Record<string, string> = {
  '/admin': 'Dashboard Overview',
  '/admin/datasets': 'Dataset & Desain',
  '/admin/extract': 'Image Extraction',
  '/admin/inspector': 'Image Inspector',
  '/admin/features': 'Feature Analysis',
  '/admin/knowledge-graph': 'Knowledge Graph Explorer',
  '/admin/claims': 'Cultural Claims Corpus',
  '/admin/pattern-sheet': 'Working Pattern Sheet',
  '/admin/experiments': 'Experiment E1–E6',
  '/admin/reports': 'Evaluation & Reports',
  '/admin/system': 'Configuration & System',
};

export function DashboardLayout() {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();
  const { data: health, isError } = useQuery({
    queryKey: ['health'],
    queryFn: api.health,
    refetchInterval: 15000,
  });

  const handleLogout = async () => {
    await api.authLogout().catch(() => {});
    authStorage.clearToken();
    navigate('/admin/login', { replace: true });
  };

  const currentTitle = ROUTE_TITLES[location.pathname] || 'UlosGraph Admin';

  return (
    <div className="min-h-screen flex bg-[#F7F8FA] text-[#263445]">
      {/* Mobile overlay */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 bg-[#233B59]/20 z-30 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Left Sidebar */}
      <aside
        className={`fixed lg:static inset-y-0 left-0 z-40 w-64 bg-white border-r border-[#E7EBF0] flex flex-col transition-transform duration-200 ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'
        }`}
      >
        <div className="h-16 px-5 flex items-center justify-between border-b border-[#E7EBF0]">
          <div className="flex items-center gap-2.5">
            <img src="/favicon.svg" alt="UlosGraph" className="w-8 h-8 rounded-lg" />
            <div className="leading-tight">
              <div className="text-sm font-semibold text-[#263445]">UlosGraph</div>
              <div className="text-[11px] text-[#788596]">DiTenun Admin Console</div>
            </div>
          </div>
          <button
            className="lg:hidden p-1 text-[#788596] hover:text-[#263445]"
            onClick={() => setSidebarOpen(false)}
            aria-label="Tutup menu"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-5">
          {NAV_GROUPS.map((group) => (
            <div key={group.label}>
              <div className="px-3 mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#788596]">
                {group.label}
              </div>
              <div className="space-y-0.5">
                {group.items.map((item) => {
                  const Icon = item.icon;
                  return (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      end={item.to === '/admin'}
                      onClick={() => setSidebarOpen(false)}
                      className={({ isActive }) =>
                        `flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                          isActive
                            ? 'bg-[#EEF4FA] text-[#233B59]'
                            : 'text-[#546476] hover:bg-[#F7F8FA] hover:text-[#263445]'
                        }`
                      }
                    >
                      <Icon className="w-4 h-4 shrink-0" />
                      <span>{item.label}</span>
                    </NavLink>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>

        <div className="p-4 border-t border-[#E7EBF0] text-xs text-[#788596]">
          <div className="font-medium text-[#263445]">Visual Feature & Cultural KG</div>
          <div className="mt-0.5">Institut Teknologi Del • DiTenun</div>
        </div>
      </aside>

      {/* Main Column */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Topbar */}
        <header className="h-16 bg-white border-b border-[#E7EBF0] px-4 lg:px-6 flex items-center justify-between sticky top-0 z-20">
          <div className="flex items-center gap-3">
            <button
              className="lg:hidden p-1.5 rounded-lg border border-[#E7EBF0] text-[#263445]"
              onClick={() => setSidebarOpen(true)}
              aria-label="Buka menu"
            >
              <Menu className="w-4 h-4" />
            </button>
            <div>
              <div className="text-[11px] text-[#788596]">UlosGraph / {currentTitle}</div>
              <div className="text-sm font-semibold text-[#263445]">{currentTitle}</div>
            </div>
          </div>

          <div className="flex items-center gap-3 text-xs">
            <div className="hidden sm:flex items-center gap-1.5 px-2.5 py-1 rounded-full border border-[#E7EBF0] bg-[#F7F8FA]">
              <Activity className={`w-3.5 h-3.5 ${isError ? 'text-[#C45E5E]' : 'text-[#39866D]'}`} />
              <span className="text-[#263445] font-medium">
                {isError ? 'Backend Offline' : `Backend Aktif (v${health?.version || '1.0.0'})`}
              </span>
            </div>
            {health?.oxigraph_stats && (
              <div className="hidden md:flex items-center gap-1.5 px-2.5 py-1 rounded-full border border-[#E7EBF0] bg-white text-[#788596]">
                <span>KG Quads:</span>
                <span className="font-semibold text-[#233B59]">{health.oxigraph_stats.total_quads}</span>
              </div>
            )}
            <Link to="/" className="btn-outline py-1 px-2.5 text-xs">
              <ExternalLink className="w-3.5 h-3.5" /> Landing Page
            </Link>
            <button onClick={handleLogout} className="btn-outline py-1 px-2.5 text-xs text-[#C45E5E] hover:bg-[#FDEFEF]">
              <LogOut className="w-3.5 h-3.5" /> Keluar
            </button>
          </div>
        </header>

        {/* Main Content (Full Width) */}
        <main className="flex-1 p-5 lg:p-8 w-full">
          <Outlet />
        </main>

        {/* Footer */}
        <footer className="border-t border-[#E7EBF0] bg-white px-6 py-3 text-xs text-[#788596] flex flex-wrap items-center justify-between gap-2">
          <span>UlosGraph v{health?.version || '1.0.0'} — ModulLidi & Ulospedia Knowledge Engine</span>
          <span>
            Konfigurasi: v{health?.config_version || '1.0.0'} • DuckDB: {health?.duckdb_exists ? 'Terhubung' : 'Belum diinisialisasi'} • Oxigraph: Aktif
          </span>
        </footer>
      </div>
    </div>
  );
}
