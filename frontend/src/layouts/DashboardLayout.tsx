import React, { useState } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  BarChart3,
  BookOpen,
  Database,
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

const NAV_ITEMS = [
  { to: '/admin', label: 'Ringkasan Dasbor', icon: LayoutDashboard },
  { to: '/admin/datasets', label: 'Dataset & Desain', icon: Database },
  { to: '/admin/extract', label: 'Ekstraksi Gambar', icon: Upload },
  { to: '/admin/inspector', label: 'Inspeksi Gambar', icon: ScanSearch },
  { to: '/admin/features', label: 'Analisis Fitur', icon: SlidersHorizontal },
  { to: '/admin/knowledge-graph', label: 'Graf Pengetahuan', icon: Network },
  { to: '/admin/claims', label: 'Klaim Budaya', icon: BookOpen },
  { to: '/admin/pattern-sheet', label: 'Lembar Pola Kerja', icon: FileText },
  { to: '/admin/experiments', label: 'Eksperimen E1–E6', icon: FlaskConical },
  { to: '/admin/reports', label: 'Evaluasi & Laporan', icon: BarChart3 },
  { to: '/admin/system', label: 'Konfigurasi & Sistem', icon: Settings },
];

export function DashboardLayout() {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const navigate = useNavigate();
  const { data: health } = useQuery({
    queryKey: ['health'],
    queryFn: api.health,
    staleTime: 30_000,
  });

  const handleLogout = async () => {
    await api.authLogout().catch(() => {});
    authStorage.clearToken();
    navigate('/admin/login', { replace: true });
  };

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
        className={`fixed lg:sticky lg:top-0 lg:h-screen inset-y-0 left-0 z-40 w-64 bg-white border-r border-[#E7EBF0] flex flex-col transition-transform duration-200 ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'
        }`}
      >
        <div className="h-16 px-5 flex items-center justify-between border-b border-[#E7EBF0] shrink-0">
          <div className="flex items-center gap-2.5">
            <img src="/favicon.svg" alt="UlosGraph" className="w-8 h-8 rounded-lg" />
            <div className="leading-tight">
              <div className="text-sm font-semibold text-[#263445]">UlosGraph</div>
              <div className="text-[11px] text-[#788596]">Panel Admin DiTenun</div>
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

        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-1">
          {NAV_ITEMS.map((item) => {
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

          <div className="pt-2 mt-2 border-t border-[#E7EBF0]">
            <button
              type="button"
              onClick={handleLogout}
              className="w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm font-medium text-[#C45E5E] hover:bg-[#FDEFEF] transition-colors"
            >
              <LogOut className="w-4 h-4 shrink-0" />
              <span>Keluar</span>
            </button>
          </div>
        </nav>
      </aside>

      {/* Main Column (Tanpa Navbar Atas) */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Tombol menu mobile saja (tersembunyi di layar besar) */}
        <div className="lg:hidden px-4 pt-4">
          <button
            type="button"
            className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg border border-[#E7EBF0] bg-white text-xs font-medium text-[#263445]"
            onClick={() => setSidebarOpen(true)}
            aria-label="Buka menu"
          >
            <Menu className="w-4 h-4" />
            <span>Menu</span>
          </button>
        </div>

        {/* Main Content (Full Width) */}
        <main className="flex-1 p-5 lg:p-8 w-full">
          <Outlet />
        </main>

        {/* Footer */}
        <footer className="border-t border-[#E7EBF0] bg-white px-6 py-3 text-xs text-[#788596] flex flex-wrap items-center justify-between gap-2">
          <span>UlosGraph v{health?.version || '1.0.0'} — Mesin Pengetahuan ModulLidi &amp; Ulospedia</span>
          <span>
            Konfigurasi: v{health?.config_version || '1.0.0'} • DuckDB: {health?.duckdb_exists ? 'Terhubung' : 'Belum diinisialisasi'} • Oxigraph: Aktif
          </span>
        </footer>
      </div>
    </div>
  );
}
