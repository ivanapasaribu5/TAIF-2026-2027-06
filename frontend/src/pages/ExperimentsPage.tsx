import React from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Play, PlayCircle } from 'lucide-react';
import { api } from '../services/api';
import { ErrorBanner, LoadingSpinner, PageHeader, StatusBadge } from '../components/UI';

const EXP_META: Record<string, { title: string; objective: string }> = {
  E1: { title: 'Uji Fungsi & Determinisme', objective: 'Menguji 100% kelulusan alur ekstraksi dan determinisme pengulangan 2x pada citra aktual.' },
  E2: { title: 'Konsistensi & Rekonstruksi Grid', objective: 'Mengukur konsistensi akurat (100%) & perkiraan (>=0,95) serta keseragaman grid.' },
  E3: { title: 'Ketahanan (Ubah Ukuran & JPEG)', objective: 'Mengukur ΔfT ubah ukuran (<=0,02), JPEG 95/75/50 (<=0,05), tingkat gagal (<=0,05), dan stabilitas lajur (>=90%).' },
  E4: { title: 'Struktur & Asal-Usul Data (SHACL)', objective: 'Memvalidasi 100% graf positif, menolak 100% graf negatif, dan kelengkapan PROV-O 1,00.' },
  E5: { title: 'Pertanyaan Kompetensi (CQ1–9, CB1–5)', objective: 'Menjalankan seluruh 14 kueri SPARQL dengan target Presisi & Recall 1,00.' },
  E6: { title: 'Draf Lembar Pola Kerja PDF', objective: 'Memeriksa 9 bagian wajib (100%), kesesuaian isi (100%), dan penelusuran SPARQL (100%).' },
};

export function ExperimentsPage() {
  const qc = useQueryClient();
  const { data, isLoading, error } = useQuery({
    queryKey: ['experiments'],
    queryFn: api.listExperiments,
  });

  const runOne = useMutation({
    mutationFn: (code: string) => api.runExperiment(code),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['experiments'] });
      qc.invalidateQueries({ queryKey: ['dashboard-summary'] });
      qc.invalidateQueries({ queryKey: ['eval-report'] });
    },
  });

  const runAll = useMutation({
    mutationFn: api.runAllExperiments,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['experiments'] });
      qc.invalidateQueries({ queryKey: ['dashboard-summary'] });
      qc.invalidateQueries({ queryKey: ['eval-report'] });
    },
  });

  if (isLoading) return <LoadingSpinner />;
  if (error) return <ErrorBanner message={(error as Error).message} />;

  const history: any[] = data?.items || [];
  const latestByCode: Record<string, any> = {};
  for (const row of history) {
    if (!latestByCode[row.experiment_code]) {
      latestByCode[row.experiment_code] = row;
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Eksperimen E1–E6"
        description="Eksekusi nyata evaluasi penelitian TA06. Target dan hasil aktual dibandingkan secara transparan tanpa manipulasi."
        actions={
          <button className="btn-primary" onClick={() => runAll.mutate()} disabled={runAll.isPending}>
            <PlayCircle className="w-4 h-4" />
            {runAll.isPending ? 'Menjalankan E1–E6...' : 'Jalankan Semua (E1–E6)'}
          </button>
        }
      />

      {(runOne.isError || runAll.isError) && (
        <ErrorBanner message={((runOne.error || runAll.error) as Error).message} />
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {(['E1', 'E2', 'E3', 'E4', 'E5', 'E6'] as const).map((code) => {
          const meta = EXP_META[code];
          const latest = latestByCode[code];
          const badge = !latest || latest.status === 'Not Evaluated'
            ? 'Not Evaluated'
            : latest.passed
              ? 'Pass'
              : 'Fail';
          return (
            <div key={code} className="card p-5 space-y-3">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-bold text-[#233B59]">{code}</span>
                    <h3 className="text-sm font-semibold text-[#263445]">{meta.title}</h3>
                  </div>
                  <p className="text-xs text-[#788596] mt-0.5">{meta.objective}</p>
                </div>
                <StatusBadge status={badge} />
              </div>

              {latest ? (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs">
                  <div className="p-2.5 rounded-lg bg-[#F7F8FA] border border-[#E7EBF0]">
                    <div className="text-[11px] font-semibold text-[#788596] mb-1">Target</div>
                    <pre className="text-[11px] overflow-x-auto">{JSON.stringify(latest.target, null, 2)}</pre>
                  </div>
                  <div className="p-2.5 rounded-lg bg-[#F7F8FA] border border-[#E7EBF0]">
                    <div className="text-[11px] font-semibold text-[#788596] mb-1">Hasil Aktual ({latest.dataset_scope})</div>
                    <pre className="text-[11px] overflow-x-auto">{JSON.stringify(latest.actual, null, 2)}</pre>
                  </div>
                </div>
              ) : (
                <div className="text-xs text-[#788596] p-3 rounded-lg bg-[#F7F8FA] border border-[#E7EBF0]">
                  Belum Dievaluasi — Belum pernah dijalankan pada basis data saat ini.
                </div>
              )}

              {latest?.notes && <div className="text-[11px] text-[#788596]">Catatan: {latest.notes}</div>}

              <div className="flex items-center justify-between pt-2 border-t border-[#E7EBF0]">
                <span className="text-[11px] text-[#788596]">
                  {latest?.executed_at ? `Terakhir: ${new Date(latest.executed_at).toLocaleString('id-ID')}` : 'Belum ada riwayat'}
                </span>
                <button
                  className="btn-outline py-1 text-xs"
                  onClick={() => runOne.mutate(code)}
                  disabled={runOne.isPending}
                >
                  <Play className="w-3.5 h-3.5" /> Jalankan {code}
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
