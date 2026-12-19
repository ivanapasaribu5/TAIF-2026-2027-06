import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, FileUp, Layers, Play } from 'lucide-react';
import { api } from '../services/api';
import { ErrorBanner, PageHeader, StatusBadge } from '../components/UI';

const PIPELINE_STAGES = [
  '1. Validasi berkas citra',
  '2. Pemisahan latar belakang',
  '3. Pemulihan grid sel (10×10 px)',
  '4. Ekstraksi fitur struktural (S1–S5)',
  '5. Ekstraksi fitur warna (C1–C4, CIEDE2000)',
  '6. Ekstraksi lajur & elemen motif',
  '7. Pembentukan Profil Fitur JSON',
  '8. Pencatatan provenance & validasi SHACL Graf',
];

export function ExtractionPage() {
  const qc = useQueryClient();
  const [files, setFiles] = useState<File[]>([]);
  const [designId, setDesignId] = useState('');
  const [ulosType, setUlosType] = useState('Harungguan');
  const [originFunction, setOriginFunction] = useState('modul_lidi');
  const [datasetGroup, setDatasetGroup] = useState('A');

  const { data: runsData } = useQuery({
    queryKey: ['runs'],
    queryFn: () => api.listRuns(30),
    refetchInterval: 5000,
  });

  const extractMutation = useMutation({
    mutationFn: async () => {
      if (files.length === 0) throw new Error('Pilih minimal satu file gambar.');
      if (files.length === 1) {
        const fd = new FormData();
        fd.append('file', files[0]);
        fd.append('design_id', designId);
        fd.append('ulos_type', ulosType);
        fd.append('origin_function', originFunction);
        fd.append('dataset_group', datasetGroup);
        return { mode: 'single', data: await api.extractUpload(fd) };
      } else {
        const fd = new FormData();
        files.forEach((f) => fd.append('files', f));
        fd.append('ulos_type', ulosType);
        fd.append('origin_function', originFunction);
        fd.append('dataset_group', datasetGroup);
        return { mode: 'batch', data: await api.extractBatchUpload(fd) };
      }
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['runs'] });
      qc.invalidateQueries({ queryKey: ['designs'] });
      qc.invalidateQueries({ queryKey: ['dashboard-summary'] });
      qc.invalidateQueries({ queryKey: ['health'] });
    },
  });

  const runs: any[] = runsData?.items || [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Ekstraksi Gambar"
        description="Jalankan alur ekstraksi fitur visual 8 tahap secara nyata dari gambar tunggal atau unggahan massal."
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Upload Form */}
        <div className="card p-5 lg:col-span-2 space-y-4">
          <div
            className="border-2 border-dashed border-[#D3DCE6] rounded-xl p-8 text-center bg-[#F7F8FA] hover:border-[#233B59] transition-colors cursor-pointer"
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              setFiles(Array.from(e.dataTransfer.files));
            }}
            onClick={() => document.getElementById('ta06-file-input')?.click()}
          >
            <FileUp className="w-8 h-8 text-[#233B59] mx-auto mb-2" />
            <p className="text-sm font-medium text-[#263445]">
              Tarik & lepas gambar PNG/JPG di sini, atau klik untuk memilih file
            </p>
            <p className="text-xs text-[#788596] mt-1">
              Mendukung unggahan tunggal (1 file) atau batch (&gt;1 file)
            </p>
            <input
              id="ta06-file-input"
              type="file"
              accept="image/*"
              multiple
              className="hidden"
              onChange={(e) => setFiles(Array.from(e.target.files || []))}
            />
          </div>

          {files.length > 0 && (
            <div className="rounded-lg border border-[#E7EBF0] p-3 bg-white text-xs space-y-1">
              <div className="font-semibold text-[#263445]">
                {files.length} file dipilih:
              </div>
              <div className="text-[#788596] truncate">
                {files.map((f) => `${f.name} (${(f.size / 1024).toFixed(1)} KB)`).join(', ')}
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <label className="space-y-1">
              <span className="text-xs font-medium text-[#263445]">ID Desain (opsional untuk batch)</span>
              <input
                className="input-base"
                placeholder="Contoh: HAR-LIDI-001"
                value={designId}
                onChange={(e) => setDesignId(e.target.value)}
                disabled={files.length > 1}
              />
            </label>
            <label className="space-y-1">
              <span className="text-xs font-medium text-[#263445]">Jenis Ulos (Metadata)</span>
              <select className="input-base" value={ulosType} onChange={(e) => setUlosType(e.target.value)}>
                <option value="Harungguan">Harungguan</option>
                <option value="Sadum">Sadum</option>
                <option value="Puca">Puca</option>
                <option value="Lainnya">Lainnya</option>
              </select>
            </label>
            <label className="space-y-1">
              <span className="text-xs font-medium text-[#263445]">Fungsi Asal Modul</span>
              <select className="input-base" value={originFunction} onChange={(e) => setOriginFunction(e.target.value)}>
                <option value="modul_lidi">Modul Lidi</option>
                <option value="modul_pewarnaan">Modul Pewarnaan</option>
                <option value="ubah_warna_manual">Ubah Warna Manual</option>
                <option value="editor">Editor</option>
                <option value="kristik">Kristik</option>
              </select>
            </label>
            <label className="space-y-1">
              <span className="text-xs font-medium text-[#263445]">Kelompok Dataset</span>
              <select className="input-base" value={datasetGroup} onChange={(e) => setDatasetGroup(e.target.value)}>
                <option value="A">Kelompok A (Kalibrasi / Benchmark)</option>
                <option value="B">Kelompok B (Evaluasi Beku)</option>
                <option value="unassigned">Belum Ditetapkan</option>
              </select>
            </label>
          </div>

          <button
            className="btn-primary w-full"
            disabled={files.length === 0 || extractMutation.isPending}
            onClick={() => extractMutation.mutate()}
          >
            <Play className="w-4 h-4" />
            {extractMutation.isPending
              ? 'Menjalankan Proses Ekstraksi...'
              : files.length > 1
                ? `Jalankan Ekstraksi Massal (${files.length} berkas)`
                : 'Jalankan Ekstraksi Fitur Visual'}
          </button>

          {extractMutation.isError && <ErrorBanner message={(extractMutation.error as Error).message} />}

          {extractMutation.isSuccess && (
            <div className="rounded-xl border border-[#C6E6DA] bg-[#EDF7F3] p-4 text-xs text-[#263445] space-y-1.5">
              <div className="flex items-center gap-2 font-semibold text-[#39866D]">
                <CheckCircle2 className="w-4 h-4" />
                Ekstraksi Selesai & Tersimpan ke DuckDB + Oxigraph
              </div>
              {extractMutation.data.mode === 'single' ? (
                <div className="space-y-1">
                  <div>
                    Profile ID: <span className="font-mono">{extractMutation.data.data.profile.profile_id}</span> •
                    Recoverability: <b>{extractMutation.data.data.profile.recoverability_status}</b> •
                    SHACL: <b>{extractMutation.data.data.shacl.conforms ? 'Valid' : 'Ditolak'}</b> ({extractMutation.data.data.kg_quads_added} quad)
                  </div>
                  <div className="flex gap-3 pt-1">
                    <Link
                      to={`/admin/inspector?profile=${encodeURIComponent(extractMutation.data.data.profile.profile_id)}`}
                      className="text-[#233B59] font-semibold underline"
                    >
                      Buka di Inspeksi Gambar →
                    </Link>
                    <Link
                      to={`/admin/features?profile=${encodeURIComponent(extractMutation.data.data.profile.profile_id)}`}
                      className="text-[#39877F] font-semibold underline"
                    >
                      Lihat Analisis Fitur →
                    </Link>
                  </div>
                </div>
              ) : (
                <div>
                  Berhasil: <b>{extractMutation.data.data.processed}</b> • Gagal: <b>{extractMutation.data.data.failed}</b>
                </div>
              )}
            </div>
          )}
        </div>

        {/* 8-Stage Pipeline Reference */}
        <div className="card p-5 space-y-3">
          <h3 className="text-sm font-semibold text-[#263445] flex items-center gap-2">
            <Layers className="w-4 h-4 text-[#233B59]" />
            Tahapan Pemrosesan Backend
          </h3>
          <ol className="space-y-2 text-xs">
            {PIPELINE_STAGES.map((st, idx) => {
              const done = extractMutation.isSuccess;
              const active = extractMutation.isPending;
              return (
                <li
                  key={st}
                  className={`p-2.5 rounded-lg border flex items-center justify-between ${
                    done
                      ? 'border-[#C6E6DA] bg-[#EDF7F3]/60 text-[#263445]'
                      : active
                        ? 'border-[#D3E1EE] bg-[#EEF4FA]/60 text-[#233B59]'
                        : 'border-[#E7EBF0] bg-[#F7F8FA] text-[#788596]'
                  }`}
                >
                  <span>{st}</span>
                  <span className="text-[10px] font-mono">{done ? '100%' : active ? '…' : `T${idx + 1}`}</span>
                </li>
              );
            })}
          </ol>
        </div>
      </div>

      {/* Run History */}
      <div className="card p-5">
        <h3 className="text-sm font-semibold text-[#263445] mb-3">Riwayat Proses Ekstraksi (Backend)</h3>
        {runs.length === 0 ? (
          <p className="text-xs text-[#788596]">Belum ada proses ekstraksi tercatat.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#E7EBF0] text-[#788596]">
                <tr>
                  <th className="py-2 pr-4">Run ID</th>
                  <th className="py-2 pr-4">Design ID</th>
                  <th className="py-2 pr-4">Konfigurasi</th>
                  <th className="py-2 pr-4">Tahap Akhir</th>
                  <th className="py-2 pr-4">Progres</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2">Mulai</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E7EBF0]">
                {runs.map((r) => (
                  <tr key={r.run_id}>
                    <td className="py-2 pr-4 font-mono text-[11px]">{r.run_id}</td>
                    <td className="py-2 pr-4 font-medium">{r.design_id}</td>
                    <td className="py-2 pr-4 text-[#788596]">v{r.config_version}</td>
                    <td className="py-2 pr-4 text-[#788596]">{r.current_stage}</td>
                    <td className="py-2 pr-4">{r.progress_pct}%</td>
                    <td className="py-2 pr-4"><StatusBadge status={r.status} /></td>
                    <td className="py-2 text-[#788596]">{new Date(r.started_at).toLocaleString('id-ID')}</td>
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
