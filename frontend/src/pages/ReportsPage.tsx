import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { AlertCircle, Download } from 'lucide-react';
import { api } from '../services/api';
import { ErrorBanner, LoadingSpinner, PageHeader } from '../components/UI';

export function ReportsPage() {
  const { data, isLoading, error } = useQuery({
    queryKey: ['eval-report'],
    queryFn: api.evaluationReport,
  });

  if (isLoading) return <LoadingSpinner />;
  if (error) return <ErrorBanner message={(error as Error).message} />;

  const summaries = data.feature_summaries || {};
  const spearman = data.spearman_correlations || {};
  const limitations: string[] = data.limitations || [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Evaluasi & Laporan"
        description="Ringkasan statistik aktual (Rata-rata, Median, IQR, Interval Kepercayaan 95% Bootstrap 1.000×), korelasi Spearman, dan keterbatasan eksperimen."
        actions={
          <a href="/api/reports/evaluation/export" className="btn-primary">
            <Download className="w-4 h-4" /> Ekspor Laporan JSON
          </a>
        }
      />

      {limitations.length > 0 && (
        <div className="rounded-xl border border-[#F0D9B5] bg-[#FDF6EC] p-4 space-y-1 text-xs text-[#7A5218]">
          <div className="font-semibold flex items-center gap-1.5 text-[#C18B43]">
            <AlertCircle className="w-4 h-4" /> Keterbatasan Eksperimen Aktual
          </div>
          <ul className="list-disc list-inside space-y-0.5">
            {limitations.map((l, i) => (
              <li key={i}>{l}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Feature Statistics Table */}
      <div className="card p-5 space-y-3">
        <h3 className="text-sm font-semibold text-[#263445]">
          Statistik Fitur Struktural (Bootstrap 1.000×, CI 95% — n = {data.total_profiles})
        </h3>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#F7F8FA] border-b border-[#E7EBF0] text-[#788596]">
              <tr>
                <th className="py-2.5 px-3">Fitur</th>
                <th className="py-2.5 px-3">n</th>
                <th className="py-2.5 px-3">Rata-rata</th>
                <th className="py-2.5 px-3">Median</th>
                <th className="py-2.5 px-3">IQR</th>
                <th className="py-2.5 px-3">CI 95% (Bootstrap)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E7EBF0]">
              {Object.entries(summaries).map(([k, s]: [string, any]) => (
                <tr key={k}>
                  <td className="py-2.5 px-3 font-semibold text-[#233B59]">{k}</td>
                  <td className="py-2.5 px-3">{s.n}</td>
                  <td className="py-2.5 px-3 font-mono">{s.mean ?? '-'}</td>
                  <td className="py-2.5 px-3 font-mono">{s.median ?? '-'}</td>
                  <td className="py-2.5 px-3 font-mono">{s.iqr ?? '-'}</td>
                  <td className="py-2.5 px-3 font-mono">
                    {s.ci95_low != null ? `[${s.ci95_low}, ${s.ci95_high}]` : '-'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Spearman Correlations */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {Object.entries(spearman).map(([k, sp]: [string, any]) => (
          <div key={k} className="card p-5 space-y-2 text-xs">
            <h3 className="text-sm font-semibold text-[#263445]">Korelasi Spearman — {sp.label}</h3>
            <div className="grid grid-cols-3 gap-2">
              <div className="p-2.5 rounded-lg bg-[#F7F8FA] border border-[#E7EBF0]">
                <div className="text-[#788596]">Sampel (n)</div>
                <div className="text-base font-semibold mt-0.5">{sp.n}</div>
              </div>
              <div className="p-2.5 rounded-lg bg-[#F7F8FA] border border-[#E7EBF0]">
                <div className="text-[#788596]">Spearman ρ</div>
                <div className="text-base font-semibold mt-0.5">{sp.rho ?? 'N/A'}</div>
              </div>
              <div className="p-2.5 rounded-lg bg-[#F7F8FA] border border-[#E7EBF0]">
                <div className="text-[#788596]">p-value</div>
                <div className="text-base font-semibold mt-0.5">{sp.p_value ?? 'N/A'}</div>
              </div>
            </div>
            <p className="text-[11px] text-[#788596]">{sp.note}</p>
          </div>
        ))}
      </div>

      {/* Group A vs B & Function Comparison */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="card p-5 space-y-2 text-xs">
          <h3 className="text-sm font-semibold text-[#263445]">Perbandingan Kelompok A vs B (S1)</h3>
          <pre className="bg-[#F7F8FA] p-3 rounded-lg border border-[#E7EBF0] overflow-x-auto text-[11px]">
            {JSON.stringify(data.group_comparison_S1 || {}, null, 2)}
          </pre>
        </div>
        <div className="card p-5 space-y-2 text-xs">
          <h3 className="text-sm font-semibold text-[#263445]">Perbandingan Fungsi Modul (S1)</h3>
          <pre className="bg-[#F7F8FA] p-3 rounded-lg border border-[#E7EBF0] overflow-x-auto text-[11px]">
            {JSON.stringify(data.function_comparison_S1 || {}, null, 2)}
          </pre>
        </div>
      </div>
    </div>
  );
}
