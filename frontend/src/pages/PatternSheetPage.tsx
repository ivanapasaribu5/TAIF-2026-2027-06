import React, { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, ChevronDown, ChevronUp, Download, ExternalLink, Eye, FilePlus2, Scroll, Trash2, X } from 'lucide-react';
import { api } from '../services/api';
import { EmptyState, ErrorBanner, LoadingSpinner, PageHeader, StatusBadge } from '../components/UI';
import { SearchableSelect } from '../components/SearchableSelect';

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
  const [searchParams] = useSearchParams();
  const [selectedDesignId, setSelectedDesignId] = useState(searchParams.get('design') || '');
  const [previewSheet, setPreviewSheet] = useState<any | null>(null);
  const [showPhysicalForm, setShowPhysicalForm] = useState(false);
  const [physicalForm, setPhysicalForm] = useState({
    ukuran_kain_cm: '',
    jumlah_benang_lungsi: '',
    kerapatan_pakan_per_cm: '',
    lapis_benang: '',
    estimasi_waktu_tenun: '',
    catatan_penenun: '',
  });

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

  useEffect(() => {
    if (!previewSheet) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setPreviewSheet(null);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [previewSheet]);

  const { data: detail } = useQuery({
    queryKey: ['design-detail', selectedDesignId],
    queryFn: () => api.getDesign(selectedDesignId),
    enabled: !!selectedDesignId,
  });

  const generateMutation = useMutation({
    mutationFn: () => {
      const cleaned = Object.fromEntries(
        Object.entries(physicalForm)
          .map(([k, v]) => [k, v.trim()])
          .filter(([, v]) => v.length > 0)
      );
      return api.generatePatternSheet({
        design_id: selectedDesignId,
        physical_params: Object.keys(cleaned).length > 0 ? cleaned : null,
      });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['design-detail', selectedDesignId] });
      qc.invalidateQueries({ queryKey: ['dashboard-summary'] });
      qc.invalidateQueries({ queryKey: ['health'] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (sheetId: string) => api.deletePatternSheet(sheetId),
    onSuccess: (_res, sheetId) => {
      if (previewSheet?.sheet_id === sheetId) {
        setPreviewSheet(null);
      }
      qc.invalidateQueries({ queryKey: ['design-detail', selectedDesignId] });
      qc.invalidateQueries({ queryKey: ['dashboard-summary'] });
      qc.invalidateQueries({ queryKey: ['public-showcase'] });
      qc.invalidateQueries({ queryKey: ['health'] });
    },
  });

  const handleDeleteSheet = (sheet: any) => {
    const ok = window.confirm(
      `Hapus permanen PDF Versi ${sheet.version} (${sheet.sheet_id})?\nFile PDF juga akan dihapus secara permanen dari penyimpanan.`
    );
    if (!ok) return;
    deleteMutation.mutate(sheet.sheet_id);
  };

  if (isLoading) return <LoadingSpinner />;

  if (designs.length === 0) {
    return (
      <div className="space-y-6">
        <PageHeader title="Lembar Pola Kerja" description="Penyusunan draf lembar pola kerja PDF langsung dari Graf Pengetahuan melalui SPARQL." />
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
        title="Lembar Pola Kerja"
        description="Bangkitkan draf lembar pola kerja PDF (9 bagian wajib + penelusuran SPARQL per bagian)."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <SearchableSelect
              className="w-72"
              placeholder="Cari ID Desain atau jenis ulos..."
              value={selectedDesignId}
              onChange={(val) => setSelectedDesignId(val)}
              options={designs.map((d) => ({
                value: d.design_id,
                label: `${d.design_id} (${d.ulos_type})`,
                sublabel: d.origin_function,
              }))}
            />
            <button
              className="btn-primary"
              onClick={() => generateMutation.mutate()}
              disabled={generateMutation.isPending}
            >
              <FilePlus2 className="w-4 h-4" />
              {generateMutation.isPending ? 'Membuat PDF...' : 'Buat Draf PDF'}
            </button>
          </div>
        }
      />

      {generateMutation.isError && <ErrorBanner message={(generateMutation.error as Error).message} />}
      {deleteMutation.isError && <ErrorBanner message={(deleteMutation.error as Error).message} />}

      {/* Prominent Draft Disclaimer */}
      <div className="rounded-xl border border-[#F0D9B5] bg-[#FDF6EC] p-4 flex items-start gap-3 text-xs text-[#7A5218]">
        <AlertTriangle className="w-4 h-4 text-[#C18B43] mt-0.5 shrink-0" />
        <div>
          <b>Peringatan Draf Digital:</b> Lembar pola kerja yang dihasilkan adalah draf awal komputasional dan <b>memerlukan pemeriksaan penenun</b>.
          Informasi fisik (ukuran kain, jumlah benang, kerapatan, lapis benang, waktu penanaman/pengangkatan) tidak pernah ditebak dari gambar — hanya diisi jika diinput eksplisit oleh penenun di bawah ini.
        </div>
      </div>

      {/* Optional Physical Parameters Input for Weavers */}
      <div className="card overflow-hidden">
        <button
          type="button"
          onClick={() => setShowPhysicalForm((v) => !v)}
          className="w-full px-4 py-3 flex items-center justify-between text-left hover:bg-[#FAFBFD] transition-colors"
        >
          <div className="text-xs font-semibold text-[#233B59]">
            Parameter Fisik Tenun Opsional (Input Penenun untuk Bagian PDF)
          </div>
          {showPhysicalForm ? (
            <ChevronUp className="w-4 h-4 text-[#788596]" />
          ) : (
            <ChevronDown className="w-4 h-4 text-[#788596]" />
          )}
        </button>
        {showPhysicalForm && (
          <div className="p-4 pt-1 border-t border-[#E7EBF0] bg-[#FAFBFD] space-y-3 text-xs">
            <p className="text-[11px] text-[#788596]">
              Kosongkan kolom yang belum diketahui; sistem akan menandainya sebagai <i>perlu diisi penenun</i> pada PDF.
            </p>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
              <div>
                <label className="block text-[11px] text-[#546476] mb-1">Ukuran Kain (cm)</label>
                <input
                  className="input-base text-xs"
                  placeholder="cth: 190 × 75 cm"
                  value={physicalForm.ukuran_kain_cm}
                  onChange={(e) => setPhysicalForm({ ...physicalForm, ukuran_kain_cm: e.target.value })}
                />
              </div>
              <div>
                <label className="block text-[11px] text-[#546476] mb-1">Jumlah Benang Lungsi</label>
                <input
                  className="input-base text-xs"
                  placeholder="cth: 480 helai"
                  value={physicalForm.jumlah_benang_lungsi}
                  onChange={(e) => setPhysicalForm({ ...physicalForm, jumlah_benang_lungsi: e.target.value })}
                />
              </div>
              <div>
                <label className="block text-[11px] text-[#546476] mb-1">Kerapatan Pakan (benang/cm)</label>
                <input
                  className="input-base text-xs"
                  placeholder="cth: 14 benang/cm"
                  value={physicalForm.kerapatan_pakan_per_cm}
                  onChange={(e) => setPhysicalForm({ ...physicalForm, kerapatan_pakan_per_cm: e.target.value })}
                />
              </div>
              <div>
                <label className="block text-[11px] text-[#546476] mb-1">Lapis Benang</label>
                <input
                  className="input-base text-xs"
                  placeholder="cth: 2 lapis katun"
                  value={physicalForm.lapis_benang}
                  onChange={(e) => setPhysicalForm({ ...physicalForm, lapis_benang: e.target.value })}
                />
              </div>
              <div>
                <label className="block text-[11px] text-[#546476] mb-1">Estimasi Waktu Penanaman / Pengangkatan</label>
                <input
                  className="input-base text-xs"
                  placeholder="cth: 5 hari kerja"
                  value={physicalForm.estimasi_waktu_tenun}
                  onChange={(e) => setPhysicalForm({ ...physicalForm, estimasi_waktu_tenun: e.target.value })}
                />
              </div>
              <div>
                <label className="block text-[11px] text-[#546476] mb-1">Catatan Penenun</label>
                <input
                  className="input-base text-xs"
                  placeholder="Catatan verifikasi alat tenun..."
                  value={physicalForm.catatan_penenun}
                  onChange={(e) => setPhysicalForm({ ...physicalForm, catatan_penenun: e.target.value })}
                />
              </div>
            </div>
          </div>
        )}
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
              <h3 className="text-xs font-semibold text-[#263445] mb-2">Komposisi Warna pada Gambar &amp; Padanan Benang ModulLidi (C001–C035)</h3>
              <div className="flex flex-wrap gap-2">
                {profile.palette.slice(0, 8).map((c: any) => (
                  <div
                    key={c.color_index}
                    className="flex items-center gap-2 px-2.5 py-1.5 rounded-lg border border-[#E7EBF0] text-xs bg-[#FAFBFD]"
                    title={
                      c.digital_candidates?.[0]
                        ? `Padanan benang ModulLidi: ${c.digital_candidates[0].code} (${c.digital_candidates[0].color_name || ''})`
                        : undefined
                    }
                  >
                    <span className="w-4 h-4 rounded border border-[#D4DCE6] shrink-0" style={{ backgroundColor: c.hex }} />
                    <span className="font-semibold text-[#263445]">{c.color_name || c.name || '-'}</span>
                    <span className="font-mono text-[10px] text-[#788596]">{c.hex}</span>
                    <span className="text-[#546476]">{(c.area_ratio * 100).toFixed(1)}%</span>
                    {c.digital_candidates?.[0] && (
                      <span className="text-[10px] font-mono text-[#39877F]">
                        ≈ {c.digital_candidates[0].code}
                        {` (${[c.digital_candidates[0].color_name, c.digital_candidates[0].hex].filter(Boolean).join(' ')})`}
                      </span>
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
                  <div key={s.sheet_id} className="p-3.5 rounded-lg border border-[#E7EBF0] bg-[#F7F8FA] space-y-2 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-[#263445]">Versi {s.version}</span>
                      <span className="text-[11px] text-[#788596]">
                        {new Date(s.created_at).toLocaleString('id-ID')}
                      </span>
                    </div>
                    <div className="text-[11px] font-mono text-[#788596] truncate" title={s.sheet_id}>
                      {s.sheet_id}
                    </div>
                    <div className="text-[11px] text-[#788596]">
                      Bagian: {s.sections?.length || 9}/9 • Klaim CB4: {s.claim_ids?.length || 0}
                    </div>
                    <div className="pt-2 border-t border-[#E7EBF0] flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-3">
                        <button
                          type="button"
                          onClick={() => setPreviewSheet(s)}
                          className="text-[#39877F] font-medium hover:underline inline-flex items-center gap-1"
                        >
                          <Eye className="w-3.5 h-3.5" /> Lihat PDF
                        </button>
                        <a
                          href={`/api/pattern-sheets/${encodeURIComponent(s.sheet_id)}/download`}
                          className="text-[#233B59] font-medium hover:underline inline-flex items-center gap-1"
                        >
                          <Download className="w-3.5 h-3.5" /> Unduh PDF
                        </a>
                      </div>
                      <button
                        type="button"
                        disabled={deleteMutation.isPending}
                        onClick={() => handleDeleteSheet(s)}
                        className="text-[#C45E5E] font-medium hover:underline inline-flex items-center gap-1 disabled:opacity-50"
                        title="Hapus permanen PDF dari database & penyimpanan"
                      >
                        <Trash2 className="w-3.5 h-3.5" /> Hapus
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Modal Pratinjau PDF Langsung */}
      {previewSheet && (
        <div
          className="fixed inset-0 z-50 bg-[#233B59]/45 flex items-center justify-center p-4 sm:p-6"
          onClick={() => setPreviewSheet(null)}
        >
          <div
            className="bg-white border border-[#E7EBF0] rounded-2xl shadow-xl w-full max-w-5xl h-[88vh] flex flex-col overflow-hidden"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="px-5 py-3.5 border-b border-[#E7EBF0] bg-[#FAFBFD] flex flex-wrap items-center justify-between gap-3">
              <div className="min-w-0">
                <h3 className="text-sm font-semibold text-[#263445]">
                  Pratinjau Lembar Pola Kerja — Versi {previewSheet.version}
                </h3>
                <p className="text-[11px] font-mono text-[#788596] truncate">{previewSheet.sheet_id}</p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <a
                  href={`/api/pattern-sheets/${encodeURIComponent(previewSheet.sheet_id)}/preview`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="btn-outline py-1.5 px-3 text-xs"
                >
                  <ExternalLink className="w-3.5 h-3.5" /> Buka di Tab Baru
                </a>
                <a
                  href={`/api/pattern-sheets/${encodeURIComponent(previewSheet.sheet_id)}/download`}
                  className="btn-primary py-1.5 px-3 text-xs"
                >
                  <Download className="w-3.5 h-3.5" /> Unduh PDF
                </a>
                <button
                  type="button"
                  onClick={() => setPreviewSheet(null)}
                  className="p-1.5 rounded-lg border border-[#E7EBF0] text-[#788596] hover:text-[#263445] hover:bg-white"
                  aria-label="Tutup pratinjau PDF"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
            </div>
            <div className="flex-1 bg-[#F1F4F8]">
              <iframe
                title={`Pratinjau ${previewSheet.sheet_id}`}
                src={`/api/pattern-sheets/${encodeURIComponent(previewSheet.sheet_id)}/preview`}
                className="w-full h-full border-0"
              />
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
