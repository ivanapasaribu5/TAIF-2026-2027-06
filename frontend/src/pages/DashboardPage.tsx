import React from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  Database,
  FileText,
  Layers,
  Network,
  RefreshCw,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../services/api';
import { EmptyState, ErrorBanner, LoadingSpinner, PageHeader, StatusBadge } from '../components/UI';

const CHART_COLORS = ['#233B59', '#39877F', '#7198BB', '#C18B43', '#39866D'];

export function DashboardPage() {
  const qc = useQueryClient();
  const { data, isLoading, error } = useQuery({
    queryKey: ['dashboard-summary'],
    queryFn: api.dashboardSummary,
    refetchInterval: 10000,
  });

  const { data: syncPrev } = useQuery({
    queryKey: ['sync-preview'],
    queryFn: () => api.syncPreview(false),
    refetchInterval: 30000,
  });

  const autoSync = useMutation({
    mutationFn: () => api.syncAuto({ limit_new: 12, include_live_ulospedia_api: true }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['dashboard-summary'] });
      qc.invalidateQueries({ queryKey: ['sync-preview'] });
      qc.invalidateQueries({ queryKey: ['designs'] });
      qc.invalidateQueries({ queryKey: ['claims'] });
      qc.invalidateQueries({ queryKey: ['health'] });
    },
  });

  if (isLoading) return <LoadingSpinner />;
  if (error) return <ErrorBanner message={(error as Error).message} />;

  const kpis = data.kpis;
  const evalStatus = data.experiment_status || {};
  const dist = data.distributions || {};
  const warnings: string[] = data.warnings || [];
  const recentRuns: any[] = data.recent_runs || [];
  const kgStats = data.kg_stats || { total_quads: 0, layers: {} };

  const kpiCards = [
    { label: 'Total Desain Terdaftar', value: kpis.total_designs, icon: Database },
    { label: 'Gambar Berhasil Diproses', value: kpis.processed_images, icon: CheckCircle2 },
    { label: 'Feature Profile', value: kpis.total_profiles, icon: Layers },
    { label: 'Fitur Exact', value: kpis.exact_features, accent: 'text-[#39866D]' },
    { label: 'Fitur Approximate', value: kpis.approximate_features, accent: 'text-[#C18B43]' },
    { label: 'Fitur Not Recoverable', value: kpis.not_recoverable_features, accent: 'text-[#C45E5E]' },
    { label: 'Klaim Budaya', value: kpis.total_claims, icon: BookOpen },
    { label: 'Graf SHACL Valid', value: kpis.valid_graphs, icon: Network },
    { label: 'Draf Lembar Pola PDF', value: kpis.total_pattern_sheets, icon: FileText },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Dashboard Overview"
        description="Kondisi aktual penelitian TA06 berdasarkan data langsung dari DuckDB dan Knowledge Graph Oxigraph."
        actions={
          <>
            <button
              className="btn-teal"
              onClick={() => autoSync.mutate()}
              disabled={autoSync.isPending}
            >
              <RefreshCw className={`w-4 h-4 ${autoSync.isPending ? 'animate-spin' : ''}`} />
              {autoSync.isPending
                ? 'Menyinkronkan ModulLidi + Ulospedia...'
                : syncPrev?.pending_new > 0
                  ? `Sinkronkan Otomatis (${syncPrev.pending_new} baru)`
                  : 'Sinkronkan Otomatis (ModulLidi + Ulospedia)'}
            </button>
            <Link to="/admin/experiments" className="btn-outline">
              Evaluasi E1–E6
            </Link>
          </>
        }
      />

      {autoSync.isError && <ErrorBanner message={(autoSync.error as Error).message} />}

      {autoSync.isSuccess && (
        <div className="rounded-xl border border-[#C6E6DA] bg-[#EDF7F3] p-4 text-xs text-[#263445] space-y-1">
          <div className="font-semibold text-[#39866D] flex items-center gap-1.5">
            <CheckCircle2 className="w-4 h-4" />
            Sinkronisasi Inkremental SHA-256 Selesai
          </div>
          <div>
            <b>ModulLidi:</b> {autoSync.data.modullidi.extracted_new} citra baru diekstrak •{' '}
            {autoSync.data.modullidi.skipped_existing_sha256} sudah ada (dilewati via SHA-256) •{' '}
            {autoSync.data.modullidi.pending_remaining} tersisa untuk batch berikutnya.
          </div>
          <div>
            <b>Ulospedia:</b> {autoSync.data.ulospedia.repo_imported_new} klaim dari repo lokal •{' '}
            {autoSync.data.ulospedia.api_imported_new} klaim dari Live API.
            {autoSync.data.ulospedia.api_warning && (
              <span className="text-[#C18B43]"> ({autoSync.data.ulospedia.api_warning})</span>
            )}
          </div>
        </div>
      )}

      {/* Warnings */}
      {warnings.length > 0 && (
        <div className="rounded-xl border border-[#F0D9B5] bg-[#FDF6EC] p-4 space-y-1.5">
          <div className="flex items-center gap-2 text-xs font-semibold text-[#C18B43] uppercase tracking-wide">
            <AlertTriangle className="w-4 h-4" />
            Peringatan Data Memerlukan Pemeriksaan
          </div>
          <ul className="list-disc list-inside text-xs text-[#7A5218] space-y-0.5">
            {warnings.map((w, i) => (
              <li key={i}>{w}</li>
            ))}
          </ul>
        </div>
      )}

      {/* KPI Grid */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
        {kpiCards.map((c) => (
          <div key={c.label} className="card p-4">
            <div className="text-xs text-[#788596] font-medium">{c.label}</div>
            <div className={`text-2xl font-semibold mt-1.5 ${c.accent || 'text-[#263445]'}`}>
              {c.value}
            </div>
          </div>
        ))}
        <div className="card p-4">
          <div className="text-xs text-[#788596] font-medium">Total Quad Oxigraph</div>
          <div className="text-2xl font-semibold mt-1.5 text-[#39877F]">{kgStats.total_quads}</div>
        </div>
      </div>

      {/* Empty state guidance if DB has 0 designs */}
      {kpis.total_designs === 0 && (
        <EmptyState
          title="Database Penelitian Belum Memiliki Desain"
          description="Seluruh KPI bernilai nol karena belum ada gambar yang diekstrak. Unggah gambar di halaman Image Extraction atau impor sampel nyata dari repository ModulLidi di halaman Dataset & Desain."
          action={
            <div className="flex gap-2">
              <Link to="/admin/extract" className="btn-primary">
                Mulai Ekstraksi Gambar
              </Link>
              <Link to="/admin/datasets" className="btn-outline">
                Buka Dataset & Desain
              </Link>
            </div>
          }
        />
      )}

      {/* Charts Row */}
      {kpis.total_designs > 0 && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <div className="card p-5">
            <h3 className="text-sm font-semibold text-[#263445] mb-3">Distribusi Jenis Ulos</h3>
            <div className="h-52">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={dist.ulos_type || []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E7EBF0" />
                  <XAxis dataKey="name" tick={{ fontSize: 11, fill: '#788596' }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#788596' }} />
                  <Tooltip />
                  <Bar dataKey="count" radius={[6, 6, 0, 0]}>
                    {(dist.ulos_type || []).map((_: any, i: number) => (
                      <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="card p-5">
            <h3 className="text-sm font-semibold text-[#263445] mb-3">Distribusi Fungsi Modul</h3>
            <div className="h-52">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={dist.origin_function || []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E7EBF0" />
                  <XAxis dataKey="name" tick={{ fontSize: 11, fill: '#788596' }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#788596' }} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#39877F" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="card p-5">
            <h3 className="text-sm font-semibold text-[#263445] mb-3">Recoverability Status</h3>
            <div className="h-52">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={dist.recoverability || []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E7EBF0" />
                  <XAxis dataKey="name" tick={{ fontSize: 11, fill: '#788596' }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#788596' }} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#7198BB" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      )}

      {/* E1-E6 Status & KG Layers */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="card p-5">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-semibold text-[#263445]">Status Eksperimen E1–E6</h3>
            <Link to="/admin/experiments" className="text-xs font-medium text-[#233B59] hover:underline">
              Kelola Eksperimen →
            </Link>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
            {(['E1', 'E2', 'E3', 'E4', 'E5', 'E6'] as const).map((code) => {
              const st = evalStatus[code] || { status: 'Not Evaluated', passed: null };
              const badge =
                st.status === 'Not Evaluated'
                  ? 'Not Evaluated'
                  : st.passed
                    ? 'Pass'
                    : 'Fail';
              return (
                <div key={code} className="rounded-lg border border-[#E7EBF0] p-3 bg-[#F7F8FA]/60">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold text-[#263445]">{code}</span>
                    <StatusBadge status={badge} />
                  </div>
                  <div className="text-[11px] text-[#788596] mt-1.5 truncate">
                    {st.executed_at ? new Date(st.executed_at).toLocaleString('id-ID') : 'Belum dievaluasi'}
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="card p-5">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-semibold text-[#263445]">Status 3 Lapisan Knowledge Graph</h3>
            <Link to="/admin/knowledge-graph" className="text-xs font-medium text-[#233B59] hover:underline">
              Buka Graph Explorer →
            </Link>
          </div>
          <div className="space-y-2.5 text-sm">
            {[
              { label: '1. Visual Features Layer', count: kgStats.layers?.visual_features ?? 0, color: 'bg-[#233B59]' },
              { label: '2. Cultural Claims Layer', count: kgStats.layers?.cultural_claims ?? 0, color: 'bg-[#39877F]' },
              { label: '3. Linking Layer', count: kgStats.layers?.linking ?? 0, color: 'bg-[#7198BB]' },
            ].map((l) => (
              <div key={l.label} className="flex items-center justify-between p-3 rounded-lg border border-[#E7EBF0]">
                <div className="flex items-center gap-2.5">
                  <span className={`w-2.5 h-2.5 rounded-full ${l.color}`} />
                  <span className="text-xs font-medium text-[#263445]">{l.label}</span>
                </div>
                <span className="text-xs font-semibold text-[#233B59]">{l.count} quad</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Recent Runs */}
      <div className="card p-5">
        <h3 className="text-sm font-semibold text-[#263445] mb-3">Aktivitas Ekstraksi Terbaru</h3>
        {recentRuns.length === 0 ? (
          <p className="text-xs text-[#788596]">Belum ada riwayat eksekusi ekstraksi.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#E7EBF0] text-[#788596]">
                <tr>
                  <th className="py-2 pr-4 font-medium">Run ID</th>
                  <th className="py-2 pr-4 font-medium">Design ID</th>
                  <th className="py-2 pr-4 font-medium">Tahap</th>
                  <th className="py-2 pr-4 font-medium">Progres</th>
                  <th className="py-2 pr-4 font-medium">Status</th>
                  <th className="py-2 font-medium">Waktu</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E7EBF0]">
                {recentRuns.map((r) => (
                  <tr key={r.run_id}>
                    <td className="py-2.5 pr-4 font-mono text-[11px]">{r.run_id}</td>
                    <td className="py-2.5 pr-4 font-medium text-[#263445]">{r.design_id}</td>
                    <td className="py-2.5 pr-4 text-[#788596]">{r.current_stage}</td>
                    <td className="py-2.5 pr-4">{r.progress_pct}%</td>
                    <td className="py-2.5 pr-4"><StatusBadge status={r.status} /></td>
                    <td className="py-2.5 text-[#788596]">{new Date(r.started_at).toLocaleString('id-ID')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
