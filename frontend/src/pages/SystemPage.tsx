import React, { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, Save, ShieldCheck } from 'lucide-react';
import { api } from '../services/api';
import { ErrorBanner, LoadingSpinner, PageHeader, StatusBadge } from '../components/UI';

export function SystemPage() {
  const qc = useQueryClient();
  const { data, isLoading, error } = useQuery({
    queryKey: ['system-info'],
    queryFn: api.systemInfo,
  });

  const [newVersion, setNewVersion] = useState('');
  const [notes, setNotes] = useState('');
  const [cellUniformity, setCellUniformity] = useState('0.8');
  const [colorMerge, setColorMerge] = useState('2.5');
  const [dryRunResult, setDryRunResult] = useState<any | null>(null);

  useEffect(() => {
    if (data?.config) {
      setNewVersion(data.config.config_version);
      setCellUniformity(String(data.config.extraction.cell_uniformity_threshold));
      setColorMerge(String(data.config.extraction.color_merge_delta_e00));
    }
  }, [data]);

  const updateCfg = useMutation({
    mutationFn: (dryRun: boolean) =>
      api.updateConfig(
        {
          config_version: newVersion,
          notes,
          extraction: {
            cell_uniformity_threshold: Number(cellUniformity),
            color_merge_delta_e00: Number(colorMerge),
          },
        },
        dryRun
      ),
    onSuccess: (res) => {
      if (res.dry_run) {
        setDryRunResult(res);
      } else {
        setDryRunResult(null);
        qc.invalidateQueries({ queryKey: ['system-info'] });
        qc.invalidateQueries({ queryKey: ['health'] });
      }
    },
  });

  if (isLoading) return <LoadingSpinner />;
  if (error) return <ErrorBanner message={(error as Error).message} />;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Konfigurasi & Sistem"
        description="Status DuckDB, Oxigraph, integrasi repositori ModulLidi & Ulospedia, konfigurasi berversi, dan catatan sistem."
      />

      {/* System Status Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 text-xs">
        <div className="card p-4 space-y-1">
          <div className="text-[#788596]">Alur Ekstraksi &amp; Konfigurasi</div>
          <div className="text-sm font-semibold text-[#263445]">
            v{data.pipeline_version} / konfigurasi v{data.config.config_version}
          </div>
          <div className="font-mono text-[11px] text-[#788596]">Hash: {data.config_hash}</div>
        </div>
        <div className="card p-4 space-y-1">
          <div className="text-[#788596]">DuckDB &amp; Oxigraph</div>
          <div className="flex items-center gap-2 mt-1">
            <StatusBadge status={data.database.exists ? 'healthy' : 'belum_diperiksa'} />
            <span className="font-semibold">{data.oxigraph.total_quads} tripel</span>
          </div>
        </div>
        <div className="card p-4 space-y-1">
          <div className="text-[#788596]">Repositori ModulLidi</div>
          <div className="flex items-center gap-2 mt-1">
            <StatusBadge status={data.repositories.modullidi.available ? 'valid' : 'invalid'} />
            <span>{data.palette_reference_count} warna (C001–C035)</span>
          </div>
          <div className="text-[11px] text-[#788596]">
            {data.repositories.modullidi.motif_assets_count} motif •{' '}
            {data.repositories.modullidi.colored_outputs_count ?? 0} pewarnaan •{' '}
            {data.repositories.modullidi.user_images_count ?? 0} pengguna •{' '}
            {data.repositories.modullidi.row_slices_count ?? 0} irisan baris
          </div>
        </div>
        <div className="card p-4 space-y-1">
          <div className="text-[#788596]">Repositori Ulospedia &amp; Sinkronisasi</div>
          <div className="flex items-center gap-2 mt-1">
            <StatusBadge status={data.repositories.ulospedia.available ? 'valid' : 'invalid'} />
            <span className="capitalize">Sinkron: {data.auto_sync?.state || 'siaga'}</span>
          </div>
          <div className="text-[11px] text-[#788596]">
            Siklus selesai: {data.auto_sync?.runs_completed ?? 0} • Interval {data.auto_sync?.auto_poll_interval_seconds ?? 120}s
          </div>
        </div>
      </div>

      {/* Full ModulLidi Metadata: Palette C001-C035, Characteristics & Optional MySQL */}
      {data.modullidi_metadata && (
        <div className="card p-5 space-y-4 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-[#263445]">
              Metadata Lengkap ModulLidi (Palet C001–C035, Karakteristik & Status MySQL)
            </h3>
            <span className="text-[11px] text-[#788596]">
              Mode Generasi: {Object.values(data.modullidi_metadata.supported_modes || {}).join(', ')}
            </span>
          </div>

          {/* 35 Thread Palette Swatches */}
          <div className="space-y-1.5">
            <div className="font-medium text-[#263445]">
              Palet Benang Digital ({(data.modullidi_metadata.palette || []).length} warna)
            </div>
            <div className="flex flex-wrap gap-1.5">
              {(data.modullidi_metadata.palette || []).map((c: any) => (
                <div
                  key={c.code}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md border border-[#E7EBF0] bg-[#FAFBFD]"
                  title={`${c.code} • ${c.color_name || '-'} • HEX ${c.hex} • HSV(${c.hsv?.join(',')})`}
                >
                  <span className="w-3.5 h-3.5 rounded-sm border border-[#D4DCE6] shrink-0" style={{ backgroundColor: c.hex }} />
                  <span className="font-mono font-semibold text-[#233B59]">{c.code}</span>
                  <span className="font-mono text-[10px] text-[#788596]">{c.hex}</span>
                  {c.color_name && <span className="text-[11px] text-[#263445] font-medium">— {c.color_name}</span>}
                </div>
              ))}
            </div>
          </div>

          {/* Optional MySQL ModulLidi Metadata Status */}
          {data.modullidi_metadata.mysql_metadata && (
            <div className="rounded-lg border border-[#E7EBF0] bg-[#FAFBFD] p-3 space-y-1">
              <div className="font-medium text-[#263445] flex items-center gap-2">
                <span>Koneksi Read-Only MySQL ModulLidi (Motif & MotifForm1):</span>
                <StatusBadge status={data.modullidi_metadata.mysql_metadata.connected ? 'healthy' : 'belum_diperiksa'} />
              </div>
              {data.modullidi_metadata.mysql_metadata.connected ? (
                <div className="text-[11px] text-[#39866D]">
                  Terhubung ke {data.modullidi_metadata.mysql_metadata.database} —{' '}
                  {data.modullidi_metadata.mysql_metadata.motif_form1_count} record MotifForm1 &{' '}
                  {data.modullidi_metadata.mysql_metadata.motif_count} record Motif terbaca.
                </div>
              ) : (
                <div className="text-[11px] text-[#788596]">
                  {data.modullidi_metadata.mysql_metadata.reason}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Parameter Configuration Editor (Versioned + Dry-Run Check) */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card p-5 space-y-3 text-xs">
          <h3 className="text-sm font-semibold text-[#263445]">Pembaruan Konfigurasi Berversi</h3>
          <p className="text-[#788596]">
            Setiap perubahan parameter wajib menaikkan <code>config_version</code> dan diperiksa sebelum diterapkan.
          </p>
          <div className="grid grid-cols-2 gap-3">
            <label className="space-y-1">
              <span className="font-medium">Config Version</span>
              <input className="input-base" value={newVersion} onChange={(e) => setNewVersion(e.target.value)} />
            </label>
            <label className="space-y-1">
              <span className="font-medium">Keseragaman Isi Sel</span>
              <input className="input-base" type="number" step="0.05" value={cellUniformity} onChange={(e) => setCellUniformity(e.target.value)} />
            </label>
            <label className="space-y-1">
              <span className="font-medium">Penggabungan Warna ΔE00</span>
              <input className="input-base" type="number" step="0.1" value={colorMerge} onChange={(e) => setColorMerge(e.target.value)} />
            </label>
            <label className="space-y-1">
              <span className="font-medium">Catatan Perubahan</span>
              <input className="input-base" placeholder="Alasan kalibrasi Kelompok A..." value={notes} onChange={(e) => setNotes(e.target.value)} />
            </label>
          </div>
          {updateCfg.isError && <ErrorBanner message={(updateCfg.error as Error).message} />}
          {dryRunResult && (
            <div className="p-3 rounded-lg bg-[#EDF7F3] border border-[#C6E6DA] text-[#39866D] flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4" />
              Pemeriksaan valid! Config hash baru: <span className="font-mono">{dryRunResult.config_hash}</span>
            </div>
          )}
          <div className="flex gap-2">
            <button className="btn-outline" onClick={() => updateCfg.mutate(true)} disabled={updateCfg.isPending}>
              <ShieldCheck className="w-4 h-4" /> Periksa (Dry-Run)
            </button>
            <button className="btn-primary" onClick={() => updateCfg.mutate(false)} disabled={updateCfg.isPending}>
              <Save className="w-4 h-4" /> Terapkan Versi Baru
            </button>
          </div>
        </div>

        <div className="card p-5 space-y-2 text-xs">
          <h3 className="text-sm font-semibold text-[#263445]">Parameter Aktif Lengkap</h3>
          <pre className="bg-[#F7F8FA] p-3 rounded-lg border border-[#E7EBF0] overflow-auto max-h-64 text-[11px]">
            {JSON.stringify(data.config.extraction, null, 2)}
          </pre>
        </div>
      </div>

      {/* Storage Paths & Logs */}
      <div className="card p-5 space-y-3 text-xs">
        <h3 className="text-sm font-semibold text-[#263445]">Log Sistem Terbaru</h3>
        <pre className="bg-[#F7F8FA] p-3 rounded-lg border border-[#E7EBF0] overflow-auto max-h-48 font-mono text-[11px] text-[#546476]">
          {(data.logs_tail || []).length > 0 ? data.logs_tail.join('\n') : 'Belum ada catatan log.'}
        </pre>
      </div>
    </div>
  );
}
