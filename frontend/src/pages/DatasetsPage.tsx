import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Download, Eye, FolderInput, Search, ShieldCheck, X } from 'lucide-react';
import { api } from '../services/api';
import { EmptyState, ErrorBanner, LoadingSpinner, PageHeader, RecoverabilityStatusGuide, StatusBadge } from '../components/UI';

export function DatasetsPage() {
  const qc = useQueryClient();
  const [search, setSearch] = useState('');
  const [ulosType, setUlosType] = useState('all');
  const [originFn, setOriginFn] = useState('all');
  const [group, setGroup] = useState('all');
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [reviewForm, setReviewForm] = useState({
    reviewer_name: '',
    type_verdict: 'sesuai',
    motif_verdict: 'sesuai',
    color_verdict: 'sesuai',
    notes: '',
  });

  const { data, isLoading, error } = useQuery({
    queryKey: ['designs', search, ulosType, originFn, group],
    queryFn: () =>
      api.listDesigns({
        search,
        ulos_type: ulosType,
        origin_function: originFn,
        dataset_group: group,
      }),
  });

  const {
    data: detail,
    isLoading: isDetailLoading,
    error: detailError,
  } = useQuery({
    queryKey: ['design-detail', selectedId],
    queryFn: () => api.getDesign(selectedId!),
    enabled: !!selectedId,
  });

  useEffect(() => {
    if (!selectedId) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setSelectedId(null);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [selectedId]);

  const importModulLidi = useMutation({
    mutationFn: () =>
      api.syncAuto({
        limit_new: 0,
        include_live_ulospedia_api: true,
        include_user_images: true,
        include_non_priority: true,
        background: true,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['designs'] });
      qc.invalidateQueries({ queryKey: ['dashboard-summary'] });
      qc.invalidateQueries({ queryKey: ['sync-preview'] });
      qc.invalidateQueries({ queryKey: ['claims'] });
      qc.invalidateQueries({ queryKey: ['health'] });
    },
  });

  const submitReview = useMutation({
    mutationFn: () => api.addDesignReview(selectedId!, { ...reviewForm, reviewer_role: 'penenun' }),
    onSuccess: () => {
      setReviewForm({ reviewer_name: '', type_verdict: 'sesuai', motif_verdict: 'sesuai', color_verdict: 'sesuai', notes: '' });
      qc.invalidateQueries({ queryKey: ['design-detail', selectedId] });
      qc.invalidateQueries({ queryKey: ['designs'] });
    },
  });

  const items: any[] = data?.items || [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Dataset & Desain"
        description="Inventaris desain aktual (Kelompok A & Kelompok B), SHA-256, status kelengkapan, dan pemeriksaan penenun."
        actions={
          <>
            <button
              className="btn-teal"
              onClick={() => importModulLidi.mutate()}
              disabled={importModulLidi.isPending}
            >
              <FolderInput className="w-4 h-4" />
              {importModulLidi.isPending ? 'Memulai Sinkronisasi...' : 'Sinkronkan Semua Aset ModulLidi'}
            </button>
            <Link to="/admin/extract" className="btn-primary">
              Unggah Gambar
            </Link>
          </>
        }
      />

      {importModulLidi.isError && <ErrorBanner message={(importModulLidi.error as Error).message} />}
      {importModulLidi.isSuccess && (
        <div className="rounded-xl border border-[#C6E6DA] bg-[#EDF7F3] px-4 py-3 text-xs text-[#39866D]">
          {importModulLidi.data.message || 'Sinkronisasi penuh ModulLidi & Ulospedia berjalan di latar belakang.'}
        </div>
      )}

      {/* Filters */}
      <div className="card p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <div className="search-box">
          <Search className="w-4 h-4 text-[#788596] shrink-0" />
          <input
            type="text"
            placeholder="Cari ID Desain / nama file..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <select className="input-base" value={ulosType} onChange={(e) => setUlosType(e.target.value)}>
          <option value="all">Semua Jenis Ulos / Kategori</option>
          <option value="Harungguan">Harungguan</option>
          <option value="Sadum">Sadum</option>
          <option value="Puca">Puca</option>
          <option value="Geometris">Geometris</option>
          <option value="Pro Geometris">Pro Geometris</option>
          <option value="Koleksi Admin">Koleksi Admin</option>
          <option value="Generated">Generated</option>
          <option value="Lainnya">Lainnya</option>
        </select>
        <select className="input-base" value={originFn} onChange={(e) => setOriginFn(e.target.value)}>
          <option value="all">Semua Fungsi Asal</option>
          <option value="modul_lidi">Modul Lidi</option>
          <option value="modul_pewarnaan">Modul Pewarnaan</option>
          <option value="ubah_warna_manual">Ubah Warna Manual</option>
          <option value="editor">Editor</option>
        </select>
        <select className="input-base" value={group} onChange={(e) => setGroup(e.target.value)}>
          <option value="all">Semua Kelompok (A & B)</option>
          <option value="A">Kelompok A</option>
          <option value="B">Kelompok B</option>
          <option value="unassigned">Belum Ditetapkan</option>
        </select>
      </div>

      {/* Panduan Status Kualitas Gambar */}
      <RecoverabilityStatusGuide />

      {isLoading ? (
        <LoadingSpinner />
      ) : error ? (
        <ErrorBanner message={(error as Error).message} />
      ) : items.length === 0 ? (
        <EmptyState
          title="Belum Ada Desain Terdaftar"
          description="Klik 'Ekstrak Sampel Nyata ModulLidi' untuk memproses motif aktual dari repository lokal ModulLidi, atau unggah gambar pada halaman Image Extraction."
        />
      ) : (
        <div className="card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#F7F8FA] border-b border-[#E7EBF0] text-[#788596]">
                <tr>
                  <th className="py-3 px-4 font-medium">ID Desain</th>
                  <th className="py-3 px-3 font-medium">Jenis Ulos</th>
                  <th className="py-3 px-3 font-medium">Fungsi Asal</th>
                  <th className="py-3 px-3 font-medium">Kelompok</th>
                  <th className="py-3 px-3 font-medium">Format / Ukuran</th>
                  <th className="py-3 px-3 font-medium">SHA-256</th>
                  <th className="py-3 px-3 font-medium">Kelengkapan</th>
                  <th className="py-3 px-3 font-medium">Akurasi Grid</th>
                  <th className="py-3 px-3 font-medium">Verifikasi</th>
                  <th className="py-3 px-4 font-medium text-right">Aksi</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E7EBF0]">
                {items.map((d) => (
                  <tr key={d.design_id} className="hover:bg-[#F7F8FA]/70">
                    <td className="py-3 px-4 font-semibold text-[#263445]">{d.design_id}</td>
                    <td className="py-3 px-3">{d.ulos_type}</td>
                    <td className="py-3 px-3 text-[#788596]">{d.origin_function}</td>
                    <td className="py-3 px-3 font-medium">Kelompok {d.dataset_group}</td>
                    <td className="py-3 px-3 text-[#788596]">
                      {d.image_format || '-'} ({d.width}×{d.height})
                    </td>
                    <td className="py-3 px-3 font-mono text-[11px] text-[#788596]">
                      {d.sha256 ? `${d.sha256.slice(0, 12)}…` : '-'}
                    </td>
                    <td className="py-3 px-3"><StatusBadge status={d.completeness_status} /></td>
                    <td className="py-3 px-3"><StatusBadge status={d.recoverability_status} /></td>
                    <td className="py-3 px-3"><StatusBadge status={d.verification_status} /></td>
                    <td className="py-3 px-4 text-right space-x-2.5 whitespace-nowrap">
                      <button
                        type="button"
                        className="text-[#233B59] hover:underline font-medium inline-flex items-center gap-1"
                        onClick={() => setSelectedId(d.design_id)}
                      >
                        <Eye className="w-3.5 h-3.5" /> Detail
                      </button>
                      {d.latest_profile_id && (
                        <>
                          <Link
                            to={`/admin/inspector?profile=${encodeURIComponent(d.latest_profile_id)}`}
                            className="text-[#233B59] hover:underline font-medium"
                          >
                            Inspeksi
                          </Link>
                          <Link
                            to={`/admin/features?profile=${encodeURIComponent(d.latest_profile_id)}`}
                            className="text-[#39877F] hover:underline font-medium"
                          >
                            Fitur
                          </Link>
                          <Link
                            to={`/admin/pattern-sheet?design=${encodeURIComponent(d.design_id)}`}
                            className="text-[#8F5E25] hover:underline font-medium"
                          >
                            PDF
                          </Link>
                        </>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Detail & 2-Weaver Review Modal */}
      {selectedId && (
        <div
          className="fixed inset-0 z-50 bg-[#233B59]/40 flex items-center justify-center p-4 sm:p-6"
          onClick={() => setSelectedId(null)}
        >
          <div
            className="bg-white border border-[#E7EBF0] rounded-2xl shadow-xl w-full max-w-5xl max-h-[90vh] flex flex-col overflow-hidden"
            onClick={(e) => e.stopPropagation()}
          >
            {/* Modal Header */}
            <div className="px-6 py-4 border-b border-[#E7EBF0] bg-[#FAFBFD] flex flex-wrap items-center justify-between gap-3">
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <h3 className="text-base font-semibold text-[#263445] truncate">Detail Desain — {selectedId}</h3>
                  {detail?.design?.recoverability_status && (
                    <StatusBadge status={detail.design.recoverability_status} />
                  )}
                </div>
                {detail?.design?.sha256 && (
                  <p className="text-[11px] font-mono text-[#788596] truncate mt-0.5">
                    SHA-256: {detail.design.sha256}
                  </p>
                )}
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {detail?.design?.latest_profile_id && (
                  <>
                    <Link
                      to={`/admin/inspector?profile=${encodeURIComponent(detail.design.latest_profile_id)}`}
                      className="btn-outline text-xs py-1.5 px-2.5"
                    >
                      Buka Inspeksi
                    </Link>
                    <Link
                      to={`/admin/features?profile=${encodeURIComponent(detail.design.latest_profile_id)}`}
                      className="btn-outline text-xs py-1.5 px-2.5"
                    >
                      Analisis Fitur
                    </Link>
                    <Link
                      to={`/admin/pattern-sheet?design=${encodeURIComponent(selectedId)}`}
                      className="btn-outline text-xs py-1.5 px-2.5"
                    >
                      Lembar Pola PDF
                    </Link>
                    <a
                      href={`/api/profiles/${encodeURIComponent(detail.design.latest_profile_id)}/download`}
                      className="btn-outline text-xs py-1.5 px-2.5"
                    >
                      <Download className="w-3.5 h-3.5" /> Unduh Profil JSON
                    </a>
                  </>
                )}
                <button
                  type="button"
                  onClick={() => setSelectedId(null)}
                  className="p-1.5 rounded-lg border border-[#E7EBF0] text-[#788596] hover:text-[#263445] hover:bg-white"
                  aria-label="Tutup detail desain"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
            </div>

            {/* Modal Body */}
            <div className="overflow-y-auto p-6 space-y-5">
              {isDetailLoading ? (
                <LoadingSpinner label="Memuat detail desain dan riwayat pemeriksaan..." />
              ) : detailError ? (
                <ErrorBanner message={(detailError as Error).message} />
              ) : detail ? (
                <>
                  {/* Metadata Strip */}
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                    <div className="rounded-lg border border-[#E7EBF0] bg-[#FAFBFD] p-3">
                      <div className="text-[11px] text-[#788596]">Jenis Ulos</div>
                      <div className="font-semibold text-[#263445] mt-0.5">{detail.design.ulos_type || '-'}</div>
                    </div>
                    <div className="rounded-lg border border-[#E7EBF0] bg-[#FAFBFD] p-3">
                      <div className="text-[11px] text-[#788596]">Fungsi Asal / Kelompok</div>
                      <div className="font-semibold text-[#263445] mt-0.5">
                        {detail.design.origin_function} • Kel. {detail.design.dataset_group}
                      </div>
                    </div>
                    <div className="rounded-lg border border-[#E7EBF0] bg-[#FAFBFD] p-3">
                      <div className="text-[11px] text-[#788596]">Format &amp; Dimensi</div>
                      <div className="font-semibold text-[#263445] mt-0.5">
                        {detail.design.image_format || '-'} ({detail.design.width}×{detail.design.height} px)
                      </div>
                    </div>
                    <div className="rounded-lg border border-[#E7EBF0] bg-[#FAFBFD] p-3">
                      <div className="text-[11px] text-[#788596]">Jumlah Lidi (Grid)</div>
                      <div className="font-semibold text-[#233B59] mt-0.5">
                        {detail.latest_profile?.grid_reference
                          ? `${detail.latest_profile.grid_reference.rows} baris × ${detail.latest_profile.grid_reference.cols} kolom`
                          : 'Belum diekstrak'}
                      </div>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
                    <div className="border border-[#E7EBF0] rounded-xl p-4 bg-[#F7F8FA] flex items-center justify-center">
                      <img
                        src={`/api/designs/${encodeURIComponent(selectedId)}/image`}
                        alt={selectedId}
                        className="max-h-64 max-w-full object-contain rounded"
                      />
                    </div>

                    <div className="space-y-3 text-xs">
                      <h4 className="font-semibold text-[#263445] flex items-center gap-1.5">
                        <ShieldCheck className="w-4 h-4 text-[#39877F]" />
                        Pemeriksaan Penenun (2 Penenun Diperlukan)
                      </h4>
                      <input
                        className="input-base"
                        placeholder="Nama penenun pemeriksa"
                        value={reviewForm.reviewer_name}
                        onChange={(e) => setReviewForm({ ...reviewForm, reviewer_name: e.target.value })}
                      />
                      <div className="grid grid-cols-3 gap-2">
                        {(['type_verdict', 'motif_verdict', 'color_verdict'] as const).map((k) => (
                          <label key={k} className="space-y-1">
                            <span className="text-[11px] text-[#788596] capitalize">{k.replace('_verdict', '')}</span>
                            <select
                              className="input-base text-xs"
                              value={reviewForm[k]}
                              onChange={(e) => setReviewForm({ ...reviewForm, [k]: e.target.value })}
                            >
                              <option value="sesuai">Sesuai</option>
                              <option value="tidak_sesuai">Tidak Sesuai</option>
                              <option value="tidak_yakin">Tidak Yakin</option>
                            </select>
                          </label>
                        ))}
                      </div>
                      <input
                        className="input-base"
                        placeholder="Catatan pemeriksaan (opsional)"
                        value={reviewForm.notes}
                        onChange={(e) => setReviewForm({ ...reviewForm, notes: e.target.value })}
                      />
                      {submitReview.isError && <ErrorBanner message={(submitReview.error as Error).message} />}
                      <button
                        type="button"
                        className="btn-primary w-full"
                        disabled={!reviewForm.reviewer_name.trim() || submitReview.isPending}
                        onClick={() => submitReview.mutate()}
                      >
                        {submitReview.isPending ? 'Menyimpan...' : 'Simpan Pemeriksaan Penenun'}
                      </button>
                    </div>

                    <div className="space-y-2 text-xs">
                      <h4 className="font-semibold text-[#263445]">
                        Riwayat Pemeriksaan ({(detail.reviews || []).length})
                      </h4>
                      {(detail.reviews || []).length === 0 ? (
                        <p className="text-[#788596]">Belum ada pemeriksaan penenun tercatat.</p>
                      ) : (
                        <div className="space-y-2 max-h-60 overflow-y-auto">
                          {detail.reviews.map((r: any) => (
                            <div key={r.review_id} className="p-2.5 rounded-lg border border-[#E7EBF0] bg-[#F7F8FA]">
                              <div className="font-medium text-[#263445]">{r.reviewer_name}</div>
                              <div className="text-[11px] text-[#788596]">
                                Jenis: {r.type_verdict} • Motif: {r.motif_verdict} • Warna: {r.color_verdict}
                              </div>
                              {r.notes && <div className="text-[11px] mt-1">{r.notes}</div>}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                </>
              ) : null}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
