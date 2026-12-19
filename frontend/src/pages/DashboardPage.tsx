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
import { EmptyState, ErrorBanner, LoadingSpinner, PageHeader, RecoverabilityStatusGuide, StatusBadge } from '../components/UI';

const CHART_COLORS = ['#233B59', '#39877F', '#7198BB', '#C18B43', '#39866D'];

export function DashboardPage() {
  const qc = useQueryClient();
  const { data, isLoading, error } = useQuery({
    queryKey: ['dashboard-summary'],
    queryFn: api.dashboardSummary,
    refetchInterval: (query) => (query.state.data?.auto_sync?.state === 'running' ? 4000 : 12000),
  });

  const { data: syncPrev } = useQuery({
    queryKey: ['sync-preview'],
    queryFn: () => api.syncPreview(true, true),
    refetchInterval: 30000,
  });

  const autoSync = useMutation({
    mutationFn: () =>
      api.syncAuto({
        limit_new: 0,
        include_live_ulospedia_api: true,
        include_user_images: true,
        include_non_priority: true,
        background: true,
      }),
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
  const bgSync = data.auto_sync || {};
  const mlMeta = data.modullidi_metadata;
  const mlInv = mlMeta?.inventory;
  const mlChars: any[] = mlMeta?.characteristics || [];
  const lidiSummary: any[] = data.lidi_summary || [];

  const kpiCards = [
    { label: 'Total Desain Terdaftar', value: kpis.total_designs, icon: Database },
    { label: 'Gambar Berhasil Diproses', value: kpis.processed_images, icon: CheckCircle2 },
    { label: 'Profil Fitur', value: kpis.total_profiles, icon: Layers },
    { label: 'Fitur exact', value: kpis.exact_features, accent: 'text-[#39866D]' },
    { label: 'Fitur approximate', value: kpis.approximate_features, accent: 'text-[#C18B43]' },
    { label: 'Fitur not_recoverable', value: kpis.not_recoverable_features, accent: 'text-[#C45E5E]' },
    { label: 'Klaim Budaya', value: kpis.total_claims, icon: BookOpen },
    { label: 'Graf SHACL Valid', value: kpis.valid_graphs, icon: Network },
    { label: 'Draf Lembar Pola PDF', value: kpis.total_pattern_sheets, icon: FileText },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Ringkasan Dasbor"
        description="Kondisi aktual penelitian TA06 dengan sinkronisasi otomatis ModulLidi & Ulospedia ke DuckDB dan Oxigraph."
        actions={
          <>
            <button
              className="btn-teal"
              onClick={() => autoSync.mutate()}
              disabled={autoSync.isPending || bgSync.state === 'running'}
            >
              <RefreshCw
                className={`w-4 h-4 ${autoSync.isPending || bgSync.state === 'running' ? 'animate-spin' : ''}`}
              />
              {bgSync.state === 'running'
                ? `Sinkronisasi Otomatis Berjalan (${bgSync.extracted_new || 0} baru)...`
                : syncPrev?.pending_new > 0
                  ? `Sinkronkan Semua Sekarang (${syncPrev.pending_new} baru)`
                  : 'Sinkronkan Ulang Semua (Otomatis)'}
            </button>
            <Link to="/admin/experiments" className="btn-outline">
              Evaluasi E1–E6
            </Link>
          </>
        }
      />

      {autoSync.isError && <ErrorBanner message={(autoSync.error as Error).message} />}

      {/* Live Automatic Background Sync Status Banner */}
      <div className="rounded-xl border border-[#DCE5F0] bg-[#F7FAFD] p-4 text-xs text-[#263445] space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="font-semibold text-[#233B59] flex items-center gap-2">
            <RefreshCw className={`w-4 h-4 text-[#39877F] ${bgSync.state === 'running' ? 'animate-spin' : ''}`} />
            <span>
              Daemon Sinkronisasi Otomatis ModulLidi & Ulospedia —{' '}
              <span className="uppercase text-[#39877F]">{bgSync.state || 'idle'}</span>
            </span>
          </div>
          <div className="text-[11px] text-[#788596]">
            Polling otomatis tiap {bgSync.auto_poll_interval_seconds || 120} detik • Siklus selesai:{' '}
            <b>{bgSync.runs_completed || 0}</b>
          </div>
        </div>
        <div className="flex flex-wrap gap-x-5 gap-y-1 text-[11px] text-[#546476]">
          {bgSync.current_file && (
            <span>
              Sedang memproses: <b className="font-mono text-[#233B59]">{bgSync.current_file}</b>
            </span>
          )}
          <span>
            <b>ModulLidi:</b> {bgSync.extracted_new ?? 0} baru • {bgSync.skipped_existing ?? 0} sudah ada (SHA-256) •{' '}
            {bgSync.failed ?? 0} gagal
          </span>
          <span>
            <b>Ulospedia:</b> {bgSync.ulospedia_repo_imported ?? 0} repo lokal •{' '}
            {bgSync.ulospedia_api_imported ?? 0} Live API
            {bgSync.ulospedia_api_warning && (
              <span className="text-[#C18B43]"> ({bgSync.ulospedia_api_warning})</span>
            )}
          </span>
        </div>
        {mlInv && (
          <div className="pt-2 border-t border-[#E7EBF0] flex flex-wrap gap-2 text-[11px]">
            <span className="px-2 py-0.5 rounded bg-white border border-[#E7EBF0]">
              Prioritas: <b>{mlInv.priority_motifs}</b>
            </span>
            <span className="px-2 py-0.5 rounded bg-white border border-[#E7EBF0]">
              Pewarnaan: <b>{mlInv.colored_outputs}</b>
            </span>
            <span className="px-2 py-0.5 rounded bg-white border border-[#E7EBF0]">
              Non-Prioritas: <b>{mlInv.non_priority_motifs}</b>
            </span>
            <span className="px-2 py-0.5 rounded bg-white border border-[#E7EBF0]">
              Gambar User: <b>{mlInv.user_images}</b>
            </span>
            <span className="px-2 py-0.5 rounded bg-white border border-[#E7EBF0]">
              Potongan Baris (Slices): <b>{mlInv.row_slices}</b>
            </span>
            <span className="px-2 py-0.5 rounded bg-white border border-[#E7EBF0]">
              Palet Benang: <b>{mlMeta?.palette?.length || 35}</b> (C001–C035)
            </span>
          </div>
        )}
      </div>

      {/* ModulLidi Characteristics Cards */}
      {mlChars.length > 0 && (
        <div className="card p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-[#263445]">
              Metadata Karakteristik Visual Ulos (ModulLidi)
            </h3>
            <span className="text-[11px] text-[#788596]">Sumber: seed_characteristics.py</span>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
            {mlChars.map((ch: any) => (
              <div key={ch.name} className="rounded-xl border border-[#E7EBF0] bg-[#FAFBFD] p-3.5 space-y-1.5">
                <div className="font-semibold text-sm text-[#233B59]">{ch.name}</div>
                <div className="text-[11px] text-[#546476] space-y-1 leading-relaxed">
                  <div><b className="text-[#263445]">Garis:</b> {ch.garis}</div>
                  <div><b className="text-[#263445]">Pola:</b> {ch.pola}</div>
                  <div><b className="text-[#263445]">Dominasi:</b> {ch.warna_dominasi}</div>
                  <div><b className="text-[#263445]">Aksen:</b> {ch.warna_aksen}</div>
                  <div><b className="text-[#263445]">Kontras:</b> {ch.kontras_warna}</div>
                </div>
              </div>
            ))}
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
          <div className="text-xs text-[#788596] font-medium">Total Tripel Oxigraph</div>
          <div className="text-2xl font-semibold mt-1.5 text-[#39877F]">{kgStats.total_quads}</div>
        </div>
      </div>

      {/* Panduan Status Kualitas Gambar */}
      <RecoverabilityStatusGuide />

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
            <h3 className="text-sm font-semibold text-[#263445] mb-3">Status Keterpulihan Grid</h3>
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

      {/* Distribusi Jumlah Lidi (Baris Grid) per Jenis Ulos */}
      {lidiSummary.length > 0 && (
        <div className="card p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-[#263445]">
              Distribusi Jumlah Lidi (Baris Grid) per Jenis Ulos
            </h3>
            <span className="text-[11px] text-[#788596]">
              Sumber: Grid digital aktual pada Feature Profile terbaru (DuckDB)
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#E7EBF0] text-[#788596]">
                <tr>
                  <th className="py-2 pr-4 font-medium">Jenis Ulos</th>
                  <th className="py-2 pr-4 font-medium">Jumlah Desain</th>
                  <th className="py-2 pr-4 font-medium">Rata-rata Lidi (Baris)</th>
                  <th className="py-2 pr-4 font-medium">Rentang Lidi (Min – Maks)</th>
                  <th className="py-2 font-medium">Rata-rata Lebar Grid (Kolom)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E7EBF0]">
                {lidiSummary.map((row: any) => (
                  <tr key={row.ulos_type}>
                    <td className="py-2.5 pr-4 font-semibold text-[#233B59]">{row.ulos_type}</td>
                    <td className="py-2.5 pr-4">{row.count}</td>
                    <td className="py-2.5 pr-4 font-mono font-semibold text-[#263445]">{row.avg_lidi} baris</td>
                    <td className="py-2.5 pr-4 font-mono text-[#546476]">
                      {row.min_lidi} – {row.max_lidi} baris
                    </td>
                    <td className="py-2.5 font-mono text-[#546476]">{row.avg_cols} kolom</td>
                  </tr>
                ))}
              </tbody>
            </table>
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
