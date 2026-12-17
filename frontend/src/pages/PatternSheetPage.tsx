import React, { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, Download, FilePlus2, Scroll } from 'lucide-react';
import { api } from '../services/api';
import { EmptyState, ErrorBanner, LoadingSpinner, PageHeader, StatusBadge } from '../components/UI';

const GUIDE_FIELDS = [
  { key: 'kerapatan_lungsi', label: 'Kerapatan lungsi', unit: 'helai/cm', def: 12 },
  { key: 'kerapatan_pakan', label: 'Kerapatan pakan', unit: 'baris/cm', def: 10 },
  { key: 'lebih_ikatan_cm', label: 'Lebih lungsi untuk ikatan', unit: 'cm', def: 30 },
  { key: 'ujung_cm', label: 'Panjang ujung (sirat/rambu)', unit: 'cm', def: 6 },
] as const;

function WeaverGuideCard({ designId }: { designId: string }) {
  const [values, setValues] = useState<Record<string, string>>(
    Object.fromEntries(GUIDE_FIELDS.map((f) => [f.key, String(f.def)])),
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const download = async () => {
    setBusy(true);
    setError(null);
    try {
      const qs = new URLSearchParams(values).toString();
      const res = await fetch(`/api/weaver-guide/${encodeURIComponent(designId)}/download?${qs}`);
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        const detail = body?.detail;
        throw new Error(typeof detail === 'string' ? detail : 'Gagal membuat lembar panduan (periksa nilai isian).');
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `panduan_penenun_${designId}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="card p-5 space-y-4">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h2 className="text-base font-semibold text-[#263445] flex items-center gap-2">
            <Scroll className="w-4 h-4 text-[#39877F]" /> Lembar Panduan Kerja Penenun
          </h2>
          <p className="text-xs text-[#788596] mt-1">
            Persiapan, mangani, penanaman lidi per lajur, tenun per baris, urutan menenun, dan catatan budaya untuk {designId}.
            Kerapatan dan ukuran fisik tidak terbaca dari gambar, jadi isi sesuai alat penenun (nilai bawaan ditandai Asumsi di PDF).
          </p>
        </div>
        <button className="btn-primary shrink-0" onClick={download} disabled={busy || !designId}>
          <Download className="w-4 h-4" />
          {busy ? 'Menyusun PDF...' : 'Unduh Lembar Panduan'}
        </button>
      </div>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        {GUIDE_FIELDS.map((f) => (
          <label key={f.key} className="text-xs text-[#263445] space-y-1">
            <span className="block font-medium">{f.label}</span>
            <div className="flex items-center gap-2">
              <input
                type="number"
                min={0}
                step="0.5"
                className="input-base w-full"
                value={values[f.key]}
                onChange={(e) => setValues((v) => ({ ...v, [f.key]: e.target.value }))}
              />
              <span className="text-[#788596] whitespace-nowrap">{f.unit}</span>
            </div>
          </label>
        ))}
      </div>
      {error && <ErrorBanner message={error} />}
    </div>
  );
}

export function PatternSheetPage() {
  const qc = useQueryClient();
  const [selectedDesignId, setSelectedDesignId] = useState('');

  const { data: designsData, isLoading } = useQuery({
    queryKey: ['designs-for-ps'],
    queryFn: () => api.listDesigns(),
  });

  const designs: any[] = (designsData?.items || []).filter((d: any) => d.latest_profile_id);

  useEffect(() => {
    if (!selectedDesignId && designs.length > 0) {
      setSelectedDesignId(designs[0].design_id);
    }
  }, [designs, selectedDesignId]);

  const { data: detail } = useQuery({
    queryKey: ['design-detail', selectedDesignId],
    queryFn: () => api.getDesign(selectedDesignId),
    enabled: !!selectedDesignId,
  });

  const generateMutation = useMutation({
    mutationFn: () => api.generatePatternSheet({ design_id: selectedDesignId }),
    onSuccess: (data: any) => {
      if (data?.sheet_id) {
        const a = document.createElement('a');
        a.href = `/api/pattern-sheets/${encodeURIComponent(data.sheet_id)}/download`;
        a.click();
      }
      qc.invalidateQueries({ queryKey: ['design-detail', selectedDesignId] });
      qc.invalidateQueries({ queryKey: ['dashboard-summary'] });
      qc.invalidateQueries({ queryKey: ['health'] });
    },
  });

  if (isLoading) return <LoadingSpinner />;

  if (designs.length === 0) {
    return (
      <div className="space-y-6">
        <PageHeader title="Working Pattern Sheet" description="Penyusunan draf lembar pola kerja PDF langsung dari Knowledge Graph melalui SPARQL." />
        <EmptyState
          title="Belum Ada Desain Siap Disusun Menjadi Lembar Pola"
          description="Ekstrak minimal satu gambar desain terlebih dahulu agar Feature Profile dan Knowledge Graph tersedia untuk pembuatan PDF."
        />
      </div>
    );
  }

  const profile = detail?.latest_profile;
  const sheets: any[] = detail?.pattern_sheets || [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Working Pattern Sheet"
        description="Bangkitkan draf lembar pola kerja PDF (9 bagian wajib + traceability SPARQL per bagian)."
        actions={
          <div className="flex items-center gap-2">
            <select
              className="input-base w-64"
              value={selectedDesignId}
              onChange={(e) => setSelectedDesignId(e.target.value)}
            >
              {designs.map((d) => (
                <option key={d.design_id} value={d.design_id}>
                  {d.design_id} ({d.ulos_type})
                </option>
              ))}
            </select>
            <button
              className="btn-primary"
              onClick={() => generateMutation.mutate()}
              disabled={generateMutation.isPending}
            >
              <FilePlus2 className="w-4 h-4" />
              {generateMutation.isPending ? 'Membuat PDF...' : 'Generate PDF'}
            </button>
          </div>
        }
      />

      {generateMutation.isError && <ErrorBanner message={(generateMutation.error as Error).message} />}

      {/* Prominent Draft Disclaimer */}
      <div className="rounded-xl border border-[#F0D9B5] bg-[#FDF6EC] p-4 flex items-start gap-3 text-xs text-[#7A5218]">
        <AlertTriangle className="w-4 h-4 text-[#C18B43] mt-0.5 shrink-0" />
        <div>
          <b>Peringatan Draf Digital:</b> Lembar pola kerja yang dihasilkan adalah draf awal komputasional dan <b>memerlukan pemeriksaan penenun</b>.
          Informasi fisik (ukuran kain, jumlah benang, kerapatan, lapis benang, waktu penanaman/pengangkatan) tidak pernah ditebak dari gambar.
        </div>
      </div>

      {selectedDesignId && <WeaverGuideCard designId={selectedDesignId} />}

      {/* Editorial Preview */}
      {profile && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="card p-6 lg:col-span-2 space-y-5">
            <div className="flex items-center justify-between border-b border-[#E7EBF0] pb-3">
              <div>
                <h2 className="text-base font-semibold text-[#263445]">Pratinjau Editorial — {profile.design_id}</h2>
                <p className="text-xs text-[#788596]">
                  Jenis Ulos: {profile.ulos_type} • Fungsi: {profile.origin_function} • Profile: {profile.profile_id}
                </p>
              </div>
              <StatusBadge status={profile.recoverability_status} />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="border border-[#E7EBF0] rounded-lg p-3 bg-[#F7F8FA] flex items-center justify-center">
                <img
                  src={`/api/designs/${encodeURIComponent(profile.design_id)}/image`}
                  alt={profile.design_id}
                  className="max-h-48 object-contain"
                />
              </div>
              <div className="space-y-2 text-xs">
                <div className="font-semibold text-[#263445]">Ringkasan Elemen Desain</div>
                <div>Grid Digital: <b>{profile.grid_reference.cols} × {profile.grid_reference.rows}</b> sel</div>
                <div>Jumlah Lajur (Bands): <b>{profile.textile_bands.length}</b></div>
                <div>Jumlah Komponen Motif: <b>{profile.motifs.length}</b> ({profile.design_elements.motif_group_count} kelompok)</div>
                <div>Kepadatan (S1): <b>{profile.structural_features.S1.value.toFixed(4)}</b></div>
                <div>Kontras (C4 ΔE00): <b>{Number(profile.color_features.C4.value).toFixed(2)}</b></div>
              </div>
            </div>

            <div>
              <h3 className="text-xs font-semibold text-[#263445] mb-2">Palet Warna & Kandidat Digital (C001–C035)</h3>
              <div className="flex flex-wrap gap-2">
                {profile.palette.slice(0, 8).map((c: any) => (
                  <div key={c.color_index} className="flex items-center gap-2 px-2.5 py-1.5 rounded-lg border border-[#E7EBF0] text-xs">
                    <span className="w-4 h-4 rounded border border-[#E7EBF0]" style={{ backgroundColor: c.hex }} />
                    <span className="font-medium">{c.name}</span>
                    <span className="font-mono text-[10px] text-[#788596]">{c.hex}</span>
                    <span className="text-[#788596]">{(c.area_ratio * 100).toFixed(1)}%</span>
                    {c.digital_candidates?.[0] && (
                      <span className="text-[10px] font-mono text-[#39877F]">≈ {c.digital_candidates[0].code}</span>
                    )}
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Generated PDF Versions */}
          <div className="card p-5 space-y-3">
            <h3 className="text-sm font-semibold text-[#263445]">Versi PDF Dihasilkan ({sheets.length})</h3>
            {sheets.length === 0 ? (
              <p className="text-xs text-[#788596]">Belum ada PDF dibuat untuk desain ini. Klik 'Generate PDF' di atas.</p>
            ) : (
              <div className="space-y-2.5">
                {sheets.map((s) => (
                  <div key={s.sheet_id} className="p-3 rounded-lg border border-[#E7EBF0] bg-[#F7F8FA] space-y-1.5 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-[#263445]">Versi {s.version}</span>
                      <a
                        href={`/api/pattern-sheets/${encodeURIComponent(s.sheet_id)}/download`}
                        className="text-[#233B59] font-medium hover:underline inline-flex items-center gap-1"
                      >
                        <Download className="w-3.5 h-3.5" /> Download PDF
                      </a>
                    </div>
                    <div className="text-[11px] font-mono text-[#788596] truncate">{s.sheet_id}</div>
                    <div className="text-[11px] text-[#788596]">
                      Bagian: {s.sections?.length || 9}/9 • Klaim CB4: {s.claim_ids?.length || 0}
                    </div>
                    <div className="text-[11px] text-[#788596]">
                      {new Date(s.created_at).toLocaleString('id-ID')}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
