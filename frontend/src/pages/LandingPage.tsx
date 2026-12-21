import React, { useEffect, useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  BookOpen,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  Download,
  ExternalLink,
  Eye,
  FileText,
  Layers,
  Search,
  X,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../services/api';
import { EmptyState, ErrorBanner, LoadingSpinner, RecoverabilityStatusGuide, StatusBadge } from '../components/UI';

const PAGE_SIZE = 12;

function formatColorRole(role: string): { label: string; cls: string } {
  const r = (role || '').toLowerCase();
  if (r === 'dominant') return { label: 'Warna Utama', cls: 'bg-[#EEF4FA] text-[#233B59] border-[#D3E0EE]' };
  if (r === 'accent') return { label: 'Warna Aksen', cls: 'bg-[#EDF7F3] text-[#2B7A72] border-[#C6E6DA]' };
  return { label: 'Warna Tambahan', cls: 'bg-[#F4F6F9] text-[#546476] border-[#E2E8F0]' };
}

function formatSimilarityLabel(deltaE00?: number | null): string | null {
  if (deltaE00 === undefined || deltaE00 === null || Number.isNaN(Number(deltaE00))) return null;
  const v = Number(deltaE00);
  if (v <= 2.0) return 'Sangat Mirip';
  if (v <= 5.0) return 'Mirip';
  return 'Mendekati';
}

export function LandingPage() {
  const [search, setSearch] = useState('');
  const [ulosFilter, setUlosFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [originFilter, setOriginFilter] = useState('all');
  const [sortBy, setSortBy] = useState('default');
  const [page, setPage] = useState(1);

  const [detailItem, setDetailItem] = useState<any | null>(null);
  const [previewPdfId, setPreviewPdfId] = useState<string | null>(null);
  const [showCharacteristics, setShowCharacteristics] = useState(true);
  const [showPaletteRef, setShowPaletteRef] = useState(false);
  const [paletteSearch, setPaletteSearch] = useState('');

  const { data, isLoading, error } = useQuery({
    queryKey: ['public-showcase'],
    queryFn: () => api.publicShowcase(),
    staleTime: 60_000,
    refetchInterval: (query) => (query.state.data?.auto_sync?.state === 'running' ? 6000 : false),
  });

  const rawItems: any[] = data?.items || [];
  const ulosTypes: string[] = data?.ulos_types || [];
  const characteristics: any[] = data?.modullidi_characteristics || [];
  const referencePalette: any[] = data?.modullidi_palette || [];
  const inventory = data?.modullidi_inventory;
  const supportedModes: Record<string, string> = data?.modullidi_supported_modes || {};
  const modeNames = Object.values(supportedModes);

  // Instant client-side filtering & sorting (< 5 ms, zero network refetch per keystroke)
  const filteredItems = useMemo(() => {
    let list = rawItems;
    if (ulosFilter !== 'all') {
      const utL = ulosFilter.toLowerCase();
      list = list.filter((it) => String(it.ulos_type || '').toLowerCase() === utL);
    }
    const q = search.trim().toLowerCase();
    if (q) {
      list = list.filter(
        (it) =>
          String(it.design_id || '').toLowerCase().includes(q) ||
          String(it.ulos_type || '').toLowerCase().includes(q) ||
          String(it.filename || '').toLowerCase().includes(q)
      );
    }
    if (statusFilter !== 'all') {
      list = list.filter((it) => it.recoverability_status === statusFilter);
    }
    if (originFilter !== 'all') {
      list = list.filter((it) => it.origin_function === originFilter);
    }
    if (sortBy === 'lidi_desc') {
      list = [...list].sort((a, b) => (b.grid?.rows || 0) - (a.grid?.rows || 0));
    } else if (sortBy === 'lidi_asc') {
      list = [...list].sort((a, b) => (a.grid?.rows || 0) - (b.grid?.rows || 0));
    } else if (sortBy === 's1_desc') {
      list = [...list].sort((a, b) => Number(b.features?.S1 || 0) - Number(a.features?.S1 || 0));
    } else if (sortBy === 'c4_desc') {
      list = [...list].sort((a, b) => Number(b.features?.C4_contrast || 0) - Number(a.features?.C4_contrast || 0));
    }
    return list;
  }, [rawItems, ulosFilter, search, statusFilter, originFilter, sortBy]);

  useEffect(() => {
    setPage(1);
  }, [search, ulosFilter, statusFilter, originFilter, sortBy]);

  const totalPages = Math.max(1, Math.ceil(filteredItems.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const paginatedItems = useMemo(() => {
    const start = (safePage - 1) * PAGE_SIZE;
    return filteredItems.slice(start, start + PAGE_SIZE);
  }, [filteredItems, safePage]);

  const filteredRefPalette = useMemo(() => {
    const q = paletteSearch.trim().toLowerCase();
    if (!q) return referencePalette;
    return referencePalette.filter(
      (c) =>
        String(c.code || '').toLowerCase().includes(q) ||
        String(c.hex || '').toLowerCase().includes(q) ||
        String(c.color_name || '').toLowerCase().includes(q)
    );
  }, [referencePalette, paletteSearch]);

  const detailRowChartData = useMemo(() => {
    const prof: number[] = detailItem?.row_activity_profile || [];
    return prof.map((v, idx) => ({ row: idx + 1, density: v }));
  }, [detailItem]);

  return (
    <div className="min-h-screen w-full bg-[#F7F8FA] text-[#263445] flex flex-col">
      {/* Full-Width Top Navbar (Tanpa tombol Admin; akses admin hanya via /admin) */}
      <header className="w-full bg-white border-b border-[#E7EBF0] sticky top-0 z-20">
        <div className="w-full px-5 sm:px-8 lg:px-10 h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <img src="/favicon.svg" alt="UlosGraph" className="w-9 h-9 rounded-lg" />
            <div>
              <div className="text-sm font-semibold text-[#263445] tracking-tight">UlosGraph</div>
              <div className="text-[11px] text-[#788596]">
                Katalog Visual ModulLidi &amp; Referensi Budaya Ulospedia
              </div>
            </div>
          </div>

          <div className="text-xs text-[#788596] hidden sm:block">
            DiTenun • Institut Teknologi Del
          </div>
        </div>
      </header>

      {/* Full-Width Header & Filter Band */}
      <section className="w-full bg-white border-b border-[#E7EBF0]">
        <div className="w-full px-5 sm:px-8 lg:px-10 py-8 space-y-5">
          <div className="space-y-1.5">
            <div className="text-xs font-semibold uppercase tracking-wider text-[#39877F]">
              Katalog Publik Hasil Ekstraksi Aktual (Pasangan 1:1)
            </div>
            <h1 className="text-2xl sm:text-3xl font-semibold text-[#263445] tracking-tight">
              Visualisasi Keluaran ModulLidi &amp; Referensi Budaya Ulospedia
            </h1>
            <p className="text-sm text-[#788596] max-w-4xl leading-relaxed">
              Setiap kartu menampilkan hasil ekstraksi fitur visual aktual (S1–S5, C1–C4, grid &amp; lajur) dari{' '}
              <b>ModulLidi</b> yang dipasangkan secara <b>1-ke-1</b> dengan satu entri budaya terkait dari{' '}
              <b>Ulospedia</b>. Klik <b>Lihat Detail</b> untuk meninjau data asli keduanya secara lengkap.
            </p>
          </div>

          {/* Metadata Overview Strip */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 pt-1">
            <div className="rounded-xl border border-[#E7EBF0] bg-[#FAFBFD] px-3.5 py-2.5 text-xs">
              <div className="text-[11px] text-[#788596]">Desain Terekstraksi</div>
              <div className="text-base font-semibold text-[#263445] mt-0.5">
                {data?.total ?? 0}{' '}
                {inventory?.total_extractable ? (
                  <span className="text-[11px] font-normal text-[#788596]">/ {inventory.total_extractable} aset</span>
                ) : null}
              </div>
            </div>
            <div className="rounded-xl border border-[#E7EBF0] bg-[#FAFBFD] px-3.5 py-2.5 text-xs">
              <div className="text-[11px] text-[#788596]">Palet Benang ModulLidi</div>
              <div className="text-base font-semibold text-[#263445] mt-0.5">
                {data?.modullidi_palette_count ?? 35}{' '}
                <span className="text-[11px] font-normal text-[#788596]">(C001–C035)</span>
              </div>
            </div>
            <div className="rounded-xl border border-[#E7EBF0] bg-[#FAFBFD] px-3.5 py-2.5 text-xs">
              <div className="text-[11px] text-[#788596]">Mode Generasi Lidi</div>
              <div className="text-base font-semibold text-[#263445] mt-0.5">
                {modeNames.length || 4} mode{' '}
                <span className="text-[11px] font-normal text-[#788596]">• {characteristics.length} ulos</span>
              </div>
              {modeNames.length > 0 && (
                <div className="text-[10px] text-[#788596] mt-0.5 truncate">{modeNames.join(', ')}</div>
              )}
            </div>
            <div className="rounded-xl border border-[#E7EBF0] bg-[#FAFBFD] px-3.5 py-2.5 text-xs">
              <div className="text-[11px] text-[#788596]">Klaim Budaya Ulospedia</div>
              <div className="text-base font-semibold text-[#39877F] mt-0.5">
                {data?.ulospedia_claims_total ?? 0} entri
              </div>
            </div>
          </div>

          {/* Search, Type Pills, Secondary Filters & Sorting */}
          <div className="space-y-3 pt-1">
            <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
              <div className="search-box lg:max-w-md">
                <Search className="w-4 h-4 text-[#788596] shrink-0" />
                <input
                  type="text"
                  placeholder="Cari ID Desain atau jenis ulos..."
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                />
              </div>

              <div className="flex flex-wrap items-center gap-2 text-xs">
                <select
                  aria-label="Filter status kualitas gambar"
                  value={statusFilter}
                  onChange={(e) => setStatusFilter(e.target.value)}
                  className="input-base h-10 py-1.5 px-3 text-xs w-44"
                >
                  <option value="all">Semua Status Gambar</option>
                  <option value="exact">exact</option>
                  <option value="approximate">approximate</option>
                  <option value="not_recoverable">not_recoverable</option>
                </select>

                <select
                  aria-label="Filter fungsi asal"
                  value={originFilter}
                  onChange={(e) => setOriginFilter(e.target.value)}
                  className="input-base h-10 py-1.5 px-3 text-xs w-44"
                >
                  <option value="all">Semua Sumber Fungsi</option>
                  <option value="modul_lidi">Modul Lidi</option>
                  <option value="modul_pewarnaan">Modul Pewarnaan</option>
                </select>

                <select
                  aria-label="Urutkan katalog"
                  value={sortBy}
                  onChange={(e) => setSortBy(e.target.value)}
                  className="input-base h-10 py-1.5 px-3 text-xs w-48"
                >
                  <option value="default">Urutan Standar</option>
                  <option value="lidi_desc">Jumlah Lidi (Terbanyak)</option>
                  <option value="lidi_asc">Jumlah Lidi (Tersedikit)</option>
                  <option value="s1_desc">Kepadatan S1 (Tertinggi)</option>
                  <option value="c4_desc">Kontras C4 ΔE00 (Tertinggi)</option>
                </select>
              </div>
            </div>

            <div className="flex items-center gap-1.5 flex-wrap text-xs">
              <button
                onClick={() => setUlosFilter('all')}
                className={`px-3.5 py-1.5 rounded-lg border font-medium transition-colors ${
                  ulosFilter === 'all'
                    ? 'bg-[#233B59] text-white border-[#233B59]'
                    : 'bg-white text-[#263445] border-[#E7EBF0] hover:bg-[#F7F8FA]'
                }`}
              >
                Semua ({data?.total ?? 0})
              </button>
              {ulosTypes.map((ut) => (
                <button
                  key={ut}
                  onClick={() => setUlosFilter(ut)}
                  className={`px-3.5 py-1.5 rounded-lg border font-medium transition-colors ${
                    ulosFilter === ut
                      ? 'bg-[#233B59] text-white border-[#233B59]'
                      : 'bg-white text-[#263445] border-[#E7EBF0] hover:bg-[#F7F8FA]'
                  }`}
                >
                  {ut}
                </button>
              ))}
            </div>
          </div>

          {/* Panduan Status Kualitas Gambar */}
          <RecoverabilityStatusGuide />

          {/* ModulLidi Characteristics Metadata Section */}
          {characteristics.length > 0 && (
            <div className="rounded-xl border border-[#E7EBF0] bg-[#FAFBFD] overflow-hidden">
              <button
                type="button"
                onClick={() => setShowCharacteristics((v) => !v)}
                className="w-full px-4 py-3 flex items-center justify-between text-left hover:bg-[#F3F6FA] transition-colors"
              >
                <div className="flex items-center gap-2 text-xs font-semibold text-[#233B59]">
                  <span>Metadata Karakteristik Visual Ulos (ModulLidi: Harungguan, Sadum, Puca)</span>
                </div>
                {showCharacteristics ? (
                  <ChevronUp className="w-4 h-4 text-[#788596]" />
                ) : (
                  <ChevronDown className="w-4 h-4 text-[#788596]" />
                )}
              </button>
              {showCharacteristics && (
                <div className="p-4 pt-1 space-y-3 text-xs">
                  <div className="rounded-lg bg-white border border-[#E7EBF0] px-3.5 py-2.5 text-[11px] text-[#546476] leading-relaxed">
                    <b className="text-[#233B59]">Tentang Lidi &amp; Jumlah Lidi (ModulLidi):</b> Setiap baris horizontal pada grid digital (10×10 px per sel) merepresentasikan <b>1 baris lidi</b> (<span className="font-mono">rows</span> / <span className="font-mono">jmlBaris</span>). Data jumlah lidi tiap desain tampil pada metrik <b>Jumlah Lidi</b> di setiap kartu katalog dan rincian <b>Jumlah Lidi (Baris Grid)</b> pada jendela <b>Lihat Detail</b>.
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                    {characteristics.map((ch: any) => (
                      <div key={ch.name} className="bg-white rounded-xl border border-[#E7EBF0] p-3.5 space-y-2">
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-sm text-[#233B59]">{ch.name}</span>
                          <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-[#EEF4FA] text-[#233B59]">
                            ModulLidi
                          </span>
                        </div>
                        <div className="space-y-1 text-[11px] text-[#546476] leading-relaxed">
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
            </div>
          )}

          {/* Collapsible Reference Palette C001-C035 */}
          {referencePalette.length > 0 && (
            <div className="rounded-xl border border-[#E7EBF0] bg-[#FAFBFD] overflow-hidden">
              <button
                type="button"
                onClick={() => setShowPaletteRef((v) => !v)}
                className="w-full px-4 py-3 flex items-center justify-between text-left hover:bg-[#F3F6FA] transition-colors"
              >
                <div className="text-xs font-semibold text-[#233B59]">
                  Referensi Palet Benang Digital ModulLidi ({referencePalette.length} warna: C001–C035 — Kode &amp; Nama Warna CIELAB)
                </div>
                {showPaletteRef ? (
                  <ChevronUp className="w-4 h-4 text-[#788596]" />
                ) : (
                  <ChevronDown className="w-4 h-4 text-[#788596]" />
                )}
              </button>
              {showPaletteRef && (
                <div className="p-4 pt-1 space-y-3 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-[11px] text-[#546476]">
                      Nama warna dihitung dinamis dari koordinat CIELAB (ΔE00) berdasarkan nilai HSV/sRGB aktual pada ModulLidi.
                    </span>
                    <div className="search-box h-8 w-56 px-2.5">
                      <Search className="w-3.5 h-3.5 text-[#788596] shrink-0" />
                      <input
                        type="text"
                        className="text-xs"
                        placeholder="Cari kode (C006) / nama warna..."
                        value={paletteSearch}
                        onChange={(e) => setPaletteSearch(e.target.value)}
                      />
                    </div>
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-5 lg:grid-cols-7 gap-2">
                    {filteredRefPalette.map((c: any) => (
                      <div
                        key={c.code}
                        className="flex items-center gap-2 px-2.5 py-2 rounded-lg bg-white border border-[#E7EBF0]"
                        title={`${c.code} • ${c.color_name || '-'} • HEX ${c.hex} • HSV(${c.hsv?.join(',')})`}
                      >
                        <span
                          className="w-5 h-5 rounded border border-[#D4DCE6] shrink-0"
                          style={{ backgroundColor: c.hex }}
                        />
                        <div className="min-w-0">
                          <div className="flex items-center gap-1">
                            <span className="font-mono font-semibold text-[11px] text-[#233B59]">{c.code}</span>
                            <span className="font-mono text-[10px] text-[#788596]">{c.hex}</span>
                          </div>
                          <div className="text-[11px] text-[#263445] font-medium truncate">{c.color_name || '-'}</div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </section>

      {/* Full-Width Paired Showcase */}
      <main className="flex-1 w-full px-5 sm:px-8 lg:px-10 py-8 space-y-6">
        {isLoading ? (
          <LoadingSpinner label="Memuat hasil ekstraksi ModulLidi & pasangan Ulospedia..." />
        ) : error ? (
          <ErrorBanner message={(error as Error).message} />
        ) : filteredItems.length === 0 ? (
          <EmptyState
            title="Tidak Ada Output yang Sesuai Filter"
            description="Ubah kata kunci pencarian atau filter jenis ulos, recoverability, dan fungsi asal untuk menampilkan katalog."
          />
        ) : (
          <>
            {/* Result Count & Top Pagination Bar */}
            <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-[#546476]">
              <div>
                Menampilkan <b>{(safePage - 1) * PAGE_SIZE + 1}–{Math.min(safePage * PAGE_SIZE, filteredItems.length)}</b> dari{' '}
                <b>{filteredItems.length}</b> desain
              </div>
              {totalPages > 1 ? (
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={safePage <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    className="btn-outline py-1.5 px-3 text-xs"
                  >
                    <ChevronLeft className="w-4 h-4" /> Sebelumnya
                  </button>
                  <span className="px-3 py-1.5 text-xs font-medium text-[#263445] bg-white border border-[#E7EBF0] rounded-lg">
                    Halaman {safePage} / {totalPages}
                  </span>
                  <button
                    type="button"
                    disabled={safePage >= totalPages}
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    className="btn-outline py-1.5 px-3 text-xs"
                  >
                    Berikutnya <ChevronRight className="w-4 h-4" />
                  </button>
                </div>
              ) : (
                <div>
                  Halaman <b>{safePage}</b> dari <b>{totalPages}</b>
                </div>
              )}
            </div>

            <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
              {paginatedItems.map((item) => (
                <article
                  key={item.profile_id}
                  className="card overflow-hidden grid grid-cols-1 md:grid-cols-12"
                >
                  {/* Left: ModulLidi Extracted Output */}
                  <div className="md:col-span-7 p-5 border-b md:border-b-0 md:border-r border-[#E7EBF0] space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="inline-flex items-center gap-1 text-[11px] font-semibold uppercase tracking-wide text-[#233B59] bg-[#EEF4FA] px-2 py-0.5 rounded">
                            <Layers className="w-3 h-3" /> ModulLidi
                          </span>
                          <h2 className="text-sm font-semibold text-[#263445]">{item.design_id}</h2>
                        </div>
                        <div className="text-xs text-[#788596] mt-0.5">
                          Jenis Ulos: <b className="text-[#263445]">{item.ulos_type}</b> • Fungsi: {item.origin_function} •{' '}
                          Grid: {item.grid.cols}×{item.grid.rows} ({item.grid.rows} lidi)
                        </div>
                      </div>
                      <StatusBadge status={item.recoverability_status} />
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-12 gap-4 items-center">
                      <div className="sm:col-span-5 bg-[#F7F8FA] border border-[#E7EBF0] rounded-lg p-3 flex items-center justify-center h-44">
                        <img
                          src={item.image_url}
                          alt={item.design_id}
                          loading="lazy"
                          decoding="async"
                          className="max-h-36 max-w-full object-contain rounded"
                        />
                      </div>

                      <div className="sm:col-span-7 space-y-3 text-xs">
                        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                          <div className="p-2.5 rounded-lg bg-[#F7F8FA] border border-[#E7EBF0]">
                            <div className="text-[11px] text-[#788596]">Jumlah Lidi</div>
                            <div className="font-semibold text-[#233B59] mt-0.5">{item.grid.rows} baris</div>
                          </div>
                          <div className="p-2.5 rounded-lg bg-[#F7F8FA] border border-[#E7EBF0]">
                            <div className="text-[11px] text-[#788596]">Kepadatan (S1)</div>
                            <div className="font-semibold text-[#263445] mt-0.5">{Number(item.features.S1).toFixed(3)}</div>
                          </div>
                          <div className="p-2.5 rounded-lg bg-[#F7F8FA] border border-[#E7EBF0]">
                            <div className="text-[11px] text-[#788596]">Lajur / Motif</div>
                            <div className="font-semibold text-[#263445] mt-0.5">
                              {item.bands_count} / {item.motifs_count}
                            </div>
                          </div>
                          <div className="p-2.5 rounded-lg bg-[#F7F8FA] border border-[#E7EBF0]">
                            <div className="text-[11px] text-[#788596]">Kontras (C4)</div>
                            <div className="font-semibold text-[#263445] mt-0.5">
                              {Number(item.features.C4_contrast).toFixed(1)}
                            </div>
                          </div>
                        </div>

                        <div>
                          <div className="text-[11px] text-[#788596] mb-1.5">Komposisi Warna &amp; Padanan Benang (C001–C035)</div>
                          <div className="flex flex-wrap gap-1.5">
                            {(item.palette || []).slice(0, 4).map((c: any, idx: number) => (
                              <span
                                key={idx}
                                className="inline-flex items-center gap-1.5 px-2 py-1 rounded border border-[#E7EBF0] bg-white text-[11px]"
                                title={
                                  c.top_candidate
                                    ? `Warna gambar: ${c.color_name || '-'} (${c.hex}) • Padanan benang ModulLidi: ${c.top_candidate}${c.top_candidate_name ? ` (${c.top_candidate_name})` : ''}${c.top_candidate_delta_e00 != null ? ` • ΔE00=${Number(c.top_candidate_delta_e00).toFixed(1)}` : ''}`
                                    : `Warna gambar: ${c.color_name || '-'} (${c.hex})`
                                }
                              >
                                <span
                                  className="w-3 h-3 rounded-sm border border-[#D4DCE6] shrink-0"
                                  style={{ backgroundColor: c.hex }}
                                />
                                <span className="text-[#263445] font-medium">{c.color_name || '-'}</span>
                                <span className="font-mono text-[10px] text-[#788596]">{c.hex}</span>
                                {c.top_candidate && (
                                  <span className="text-[#39877F] font-mono">
                                    ≈{c.top_candidate}
                                    {c.top_candidate_name ? ` ${c.top_candidate_name}` : ''}
                                  </span>
                                )}
                              </span>
                            ))}
                          </div>
                        </div>

                        <div className="flex flex-wrap items-center gap-2 pt-0.5">
                          <button
                            type="button"
                            onClick={() => setDetailItem(item)}
                            className="btn-primary py-1.5 px-3 text-xs"
                          >
                            <Eye className="w-3.5 h-3.5" /> Lihat Detail
                          </button>
                          {item.pattern_sheet_id && (
                            <button
                              type="button"
                              onClick={() => setPreviewPdfId(item.pattern_sheet_id)}
                              className="btn-outline py-1.5 px-3 text-xs"
                            >
                              <FileText className="w-3.5 h-3.5" /> Lihat PDF
                            </button>
                          )}
                        </div>
                      </div>
                    </div>
                  </div>

                  {/* Right: Single Paired Ulospedia Entry (1-to-1) */}
                  <div className="md:col-span-5 p-5 bg-[#FAFBFD] flex flex-col justify-between space-y-3">
                    <div className="space-y-3">
                      <div className="flex items-center justify-between gap-2">
                        <span className="inline-flex items-center gap-1 text-[11px] font-semibold uppercase tracking-wide text-[#39877F] bg-[#EDF7F3] px-2 py-0.5 rounded">
                          <BookOpen className="w-3 h-3" /> Pasangan Ulospedia (1:1)
                        </span>
                        {item.paired_ulospedia && <StatusBadge status={item.paired_ulospedia.status} />}
                      </div>

                      {item.paired_ulospedia ? (
                        <>
                          <div className="text-xs font-semibold text-[#263445]">
                            {item.paired_ulospedia.ulos_type} —{' '}
                            <span className="capitalize text-[#39877F]">{item.paired_ulospedia.category}</span>
                          </div>
                          <p className="text-xs text-[#263445] leading-relaxed line-clamp-5">
                            {item.paired_ulospedia.statement}
                          </p>
                        </>
                      ) : (
                        <p className="text-xs text-[#788596] leading-relaxed">
                          Belum ada data klaim Ulospedia yang tersinkronisasi untuk dipasangkan dengan desain ini.
                        </p>
                      )}
                    </div>

                    {item.paired_ulospedia && (
                      <div className="pt-3 border-t border-[#E7EBF0] text-[11px] text-[#788596] space-y-0.5">
                        <div>
                          <b>Sumber:</b> {item.paired_ulospedia.source_title}
                          {item.paired_ulospedia.page_or_line ? ` (${item.paired_ulospedia.page_or_line})` : ''}
                        </div>
                        <div>
                          <b>Tipe Pasangan:</b>{' '}
                          {item.pair_match_type === 'exact_ulos_type'
                            ? 'Cocok langsung berdasarkan jenis ulos'
                            : 'Konteks umum Ulospedia'}
                        </div>
                      </div>
                    )}
                  </div>
                </article>
              ))}
            </div>
          </>
        )}
      </main>

      {/* Detail Modal: Data Asli ModulLidi & Ulospedia */}
      {detailItem && (
        <div
          className="fixed inset-0 z-50 bg-[#233B59]/35 flex items-center justify-center p-4 sm:p-6"
          onClick={() => setDetailItem(null)}
        >
          <div
            className="bg-white border border-[#E7EBF0] rounded-2xl shadow-xl w-full max-w-5xl max-h-[90vh] flex flex-col overflow-hidden"
            onClick={(e) => e.stopPropagation()}
          >
            {/* Modal Header */}
            <div className="px-6 py-4 border-b border-[#E7EBF0] flex items-center justify-between gap-4 bg-[#FAFBFD]">
              <div>
                <div className="flex items-center gap-2">
                  <h2 className="text-base font-semibold text-[#263445]">{detailItem.design_id}</h2>
                  <StatusBadge status={detailItem.recoverability_status} />
                </div>
                <p className="text-xs text-[#788596] mt-0.5">
                  Detail Data Asli — ModulLidi ({detailItem.ulos_type}) &amp; Pasangan Ulospedia
                </p>
              </div>
              <button
                type="button"
                onClick={() => setDetailItem(null)}
                className="p-1.5 rounded-lg border border-[#E7EBF0] text-[#788596] hover:text-[#263445] hover:bg-white"
                aria-label="Tutup detail"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Modal Body */}
            <div className="overflow-y-auto p-6 grid grid-cols-1 lg:grid-cols-12 gap-6">
              {/* Left Column: Raw ModulLidi Data */}
              <div className="lg:col-span-7 space-y-5">
                <div className="flex items-center justify-between">
                  <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-[#233B59] bg-[#EEF4FA] px-2.5 py-1 rounded">
                    <Layers className="w-3.5 h-3.5" /> Data Asli ModulLidi
                  </span>
                  {detailItem.pattern_sheet_id && (
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => setPreviewPdfId(detailItem.pattern_sheet_id)}
                        className="btn-outline py-1 px-2.5 text-xs"
                      >
                        <FileText className="w-3.5 h-3.5" /> Lihat PDF
                      </button>
                      <a
                        href={`/api/pattern-sheets/${encodeURIComponent(detailItem.pattern_sheet_id)}/download`}
                        className="btn-outline py-1 px-2.5 text-xs"
                      >
                        <Download className="w-3.5 h-3.5" /> Unduh PDF
                      </a>
                    </div>
                  )}
                </div>

                {/* Large Original Image */}
                <div className="bg-[#F7F8FA] border border-[#E7EBF0] rounded-xl p-4 flex items-center justify-center">
                  <img
                    src={detailItem.image_url}
                    alt={detailItem.design_id}
                    className="max-h-64 max-w-full object-contain rounded"
                  />
                </div>

                {/* Metadata Table */}
                <div className="rounded-xl border border-[#E7EBF0] overflow-hidden text-xs">
                  <div className="bg-[#F7F8FA] px-3.5 py-2 font-semibold text-[#263445] border-b border-[#E7EBF0]">
                    Identitas &amp; Metadata Citra
                  </div>
                  <div className="grid grid-cols-2 divide-y divide-[#E7EBF0]">
                    <div className="px-3.5 py-2 text-[#788596]">ID Desain</div>
                    <div className="px-3.5 py-2 font-mono text-[#263445]">{detailItem.design_id}</div>
                    <div className="px-3.5 py-2 text-[#788596]">ID Profil</div>
                    <div className="px-3.5 py-2 font-mono text-[#263445] break-all">{detailItem.profile_id}</div>
                    <div className="px-3.5 py-2 text-[#788596]">Jenis Ulos / Fungsi Asal</div>
                    <div className="px-3.5 py-2 text-[#263445] font-medium">
                      {detailItem.ulos_type} • {detailItem.origin_function}
                    </div>
                    <div className="px-3.5 py-2 text-[#788596]">Format &amp; Dimensi Asli</div>
                    <div className="px-3.5 py-2 text-[#263445]">
                      {detailItem.image_format} ({detailItem.dimensions?.[0]} × {detailItem.dimensions?.[1]} px, {detailItem.orientation})
                    </div>
                    <div className="px-3.5 py-2 text-[#788596]">Jumlah Lidi (Baris Grid) &amp; Keseragaman</div>
                    <div className="px-3.5 py-2 text-[#263445]">
                      <b>{detailItem.grid.rows} baris lidi</b> × {detailItem.grid.cols} kolom ({(detailItem.grid.uniformity * 100).toFixed(1)}%)
                    </div>
                    <div className="px-3.5 py-2 text-[#788596]">SHA-256</div>
                    <div className="px-3.5 py-2 font-mono text-[11px] text-[#546476] break-all">{detailItem.sha256}</div>
                  </div>
                </div>

                {/* Structural & Color Features */}
                <div className="rounded-xl border border-[#E7EBF0] overflow-hidden text-xs">
                  <div className="bg-[#F7F8FA] px-3.5 py-2 font-semibold text-[#263445] border-b border-[#E7EBF0]">
                    Hasil Ekstraksi Fitur Visual (S1–S5 &amp; C2/C4)
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 p-3.5">
                    {[
                      ['S1 Kepadatan', Number(detailItem.features.S1).toFixed(4)],
                      ['S2 Ketebalan', Number(detailItem.features.S2).toFixed(4)],
                      ['S3 Periodisitas', Number(detailItem.features.S3).toFixed(4)],
                      ['S4 Fragmentasi', Number(detailItem.features.S4).toFixed(4)],
                      ['S5 Aktivitas Baris', Number(detailItem.features.S5).toFixed(4)],
                      ['C2 Warna Dominan', String(detailItem.features.C2_dominant)],
                      ['C4 Kontras ΔE00', Number(detailItem.features.C4_contrast).toFixed(2)],
                      ['Lajur / Motif', `${detailItem.bands_count} / ${detailItem.motifs_count}`],
                    ].map(([lbl, val]) => (
                      <div key={lbl} className="p-2.5 rounded-lg bg-[#F7F8FA] border border-[#E7EBF0]">
                        <div className="text-[11px] text-[#788596]">{lbl}</div>
                        <div className="font-mono font-semibold text-[#263445] mt-0.5">{val}</div>
                      </div>
                    ))}
                  </div>
                </div>

                {/* S5 Row Activity Mini-Chart */}
                {detailRowChartData.length > 0 && (
                  <div className="rounded-xl border border-[#E7EBF0] overflow-hidden text-xs">
                    <div className="bg-[#F7F8FA] px-3.5 py-2 font-semibold text-[#263445] border-b border-[#E7EBF0] flex items-center justify-between">
                      <span>Profil Aktivitas Baris Lidi (S5)</span>
                      <span className="text-[11px] font-normal text-[#788596]">
                        {detailRowChartData.length} baris lidi
                      </span>
                    </div>
                    <div className="p-3 h-40">
                      <ResponsiveContainer width="100%" height="100%">
                        <AreaChart data={detailRowChartData}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#E7EBF0" />
                          <XAxis dataKey="row" tick={{ fontSize: 10, fill: '#788596' }} />
                          <YAxis domain={[0, 1]} tick={{ fontSize: 10, fill: '#788596' }} width={32} />
                          <Tooltip
                            formatter={(val: any) => [Number(val).toFixed(3), 'Kepadatan Baris']}
                            labelFormatter={(lbl) => `Baris Lidi #${lbl}`}
                          />
                          <Area type="monotone" dataKey="density" stroke="#233B59" fill="#7198BB" fillOpacity={0.28} />
                        </AreaChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                )}

                {/* Palette Table */}
                <div className="rounded-xl border border-[#E7EBF0] overflow-hidden text-xs">
                  <div className="bg-[#F7F8FA] px-3.5 py-2.5 border-b border-[#E7EBF0] space-y-0.5">
                    <div className="font-semibold text-[#263445]">
                      Komposisi Warna pada Gambar &amp; Padanan Benang ModulLidi (C001–C035)
                    </div>
                    <div className="text-[11px] text-[#788596]">
                      Menampilkan warna yang terlihat pada gambar, porsi bidang kainnya, serta kode benang terdekat dari katalog ModulLidi (perlu dicocokkan dengan benang fisik saat menenun).
                    </div>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-left">
                      <thead className="border-b border-[#E7EBF0] text-[#788596] bg-[#FAFBFD]">
                        <tr>
                          <th className="py-2 px-3.5 font-medium">Warna pada Gambar</th>
                          <th className="py-2 px-3 font-medium">Peran Warna</th>
                          <th className="py-2 px-3 font-medium">Porsi Bidang Kain</th>
                          <th className="py-2 px-3.5 font-medium">Padanan Benang ModulLidi</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#E7EBF0]">
                        {(detailItem.palette || []).map((c: any, idx: number) => {
                          const roleInfo = formatColorRole(c.role);
                          const pct = Number((c.area_ratio || 0) * 100);
                          const simLabel = formatSimilarityLabel(c.top_candidate_delta_e00);
                          return (
                            <tr key={idx}>
                              <td className="py-2.5 px-3.5">
                                <div className="flex items-center gap-2.5">
                                  <span
                                    className="w-5 h-5 rounded border border-[#D4DCE6] shrink-0"
                                    style={{ backgroundColor: c.hex }}
                                  />
                                  <div className="leading-tight">
                                    <div className="font-semibold text-[#263445]">{c.color_name || '-'}</div>
                                    <div className="font-mono text-[10px] text-[#788596]">{c.hex}</div>
                                  </div>
                                </div>
                              </td>
                              <td className="py-2.5 px-3">
                                <span className={`inline-block px-2 py-0.5 rounded-md border text-[11px] font-medium ${roleInfo.cls}`}>
                                  {roleInfo.label}
                                </span>
                              </td>
                              <td className="py-2.5 px-3">
                                <div className="flex items-center gap-2">
                                  <span className="font-semibold text-[#263445] w-12">{pct.toFixed(1)}%</span>
                                  <div className="w-16 h-1.5 rounded-full bg-[#E7EBF0] overflow-hidden hidden sm:block">
                                    <div
                                      className="h-full rounded-full bg-[#233B59]"
                                      style={{ width: `${Math.min(100, Math.max(2, pct))}%` }}
                                    />
                                  </div>
                                </div>
                              </td>
                              <td className="py-2.5 px-3.5">
                                {c.top_candidate ? (
                                  <div
                                    className="inline-flex flex-wrap items-center gap-1.5"
                                    title={
                                      c.top_candidate_name
                                        ? `Katalog ModulLidi ${c.top_candidate}: ${c.top_candidate_name} (${c.top_candidate_hex || ''})${c.top_candidate_delta_e00 != null ? ` • ΔE00 = ${Number(c.top_candidate_delta_e00).toFixed(2)}` : ''}`
                                        : undefined
                                    }
                                  >
                                    {c.top_candidate_hex && (
                                      <span
                                        className="w-3.5 h-3.5 rounded-sm border border-[#D4DCE6] shrink-0"
                                        style={{ backgroundColor: c.top_candidate_hex }}
                                      />
                                    )}
                                    <span className="font-mono font-semibold text-[#39877F] bg-[#EDF7F3] px-1.5 py-0.5 rounded">
                                      {c.top_candidate}
                                    </span>
                                    {c.top_candidate_name && (
                                      <span className="font-medium text-[#263445]">{c.top_candidate_name}</span>
                                    )}
                                    {c.top_candidate_hex && (
                                      <span className="font-mono text-[10px] text-[#788596]">{c.top_candidate_hex}</span>
                                    )}
                                    {simLabel && (
                                      <span className="text-[11px] text-[#546476]">• {simLabel}</span>
                                    )}
                                    {c.top_candidate_delta_e00 != null && (
                                      <span className="font-mono text-[10px] text-[#788596]">
                                        (ΔE00 {Number(c.top_candidate_delta_e00).toFixed(1)})
                                      </span>
                                    )}
                                  </div>
                                ) : (
                                  <span className="text-[#788596]">-</span>
                                )}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </div>

                {/* Matched ModulLidi Visual Characteristic */}
                {detailItem.modullidi_characteristic && (
                  <div className="rounded-xl border border-[#E7EBF0] overflow-hidden text-xs">
                    <div className="bg-[#F7F8FA] px-3.5 py-2 font-semibold text-[#263445] border-b border-[#E7EBF0]">
                      Karakteristik Visual Referensi ModulLidi ({detailItem.modullidi_characteristic.name})
                    </div>
                    <div className="p-3.5 space-y-1.5 text-[11px] text-[#546476] leading-relaxed">
                      <div><b className="text-[#263445]">Garis:</b> {detailItem.modullidi_characteristic.garis}</div>
                      <div><b className="text-[#263445]">Pola:</b> {detailItem.modullidi_characteristic.pola}</div>
                      <div><b className="text-[#263445]">Warna Dominasi:</b> {detailItem.modullidi_characteristic.warna_dominasi}</div>
                      <div><b className="text-[#263445]">Warna Aksen:</b> {detailItem.modullidi_characteristic.warna_aksen}</div>
                      <div><b className="text-[#263445]">Kontras Warna:</b> {detailItem.modullidi_characteristic.kontras_warna}</div>
                    </div>
                  </div>
                )}
              </div>

              {/* Right Column: Raw Paired Ulospedia Data */}
              <div className="lg:col-span-5 space-y-4">
                <div className="flex items-center justify-between">
                  <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-[#39877F] bg-[#EDF7F3] px-2.5 py-1 rounded">
                    <BookOpen className="w-3.5 h-3.5" /> Data Asli Ulospedia (1:1)
                  </span>
                  {detailItem.paired_ulospedia && <StatusBadge status={detailItem.paired_ulospedia.status} />}
                </div>

                {detailItem.paired_ulospedia ? (
                  <div className="space-y-4 text-xs">
                    <div className="rounded-xl border border-[#E7EBF0] bg-[#FAFBFD] p-4 space-y-2.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-semibold text-sm text-[#263445]">
                          {detailItem.paired_ulospedia.ulos_type}
                        </span>
                        <span className="px-2 py-0.5 rounded bg-white border border-[#E7EBF0] text-[#39877F] capitalize font-medium">
                          {detailItem.paired_ulospedia.category}
                        </span>
                      </div>
                      <p className="text-sm text-[#263445] leading-relaxed">
                        {detailItem.paired_ulospedia.statement}
                      </p>
                    </div>

                    {detailItem.paired_ulospedia.quote && (
                      <div className="rounded-xl border-l-4 border-[#39877F] bg-[#F7F8FA] p-4 space-y-1">
                        <div className="text-[11px] font-semibold uppercase tracking-wide text-[#788596]">
                          Kutipan Asli Sumber
                        </div>
                        <p className="text-xs italic text-[#263445] leading-relaxed">
                          "{detailItem.paired_ulospedia.quote}"
                        </p>
                      </div>
                    )}

                    <div className="rounded-xl border border-[#E7EBF0] overflow-hidden">
                      <div className="bg-[#F7F8FA] px-3.5 py-2 font-semibold text-[#263445] border-b border-[#E7EBF0]">
                        Asal-Usul &amp; Sumber Asli Ulospedia
                      </div>
                      <div className="divide-y divide-[#E7EBF0]">
                        <div className="px-3.5 py-2.5">
                          <div className="text-[11px] text-[#788596]">ID Klaim</div>
                          <div className="font-mono text-[#263445] mt-0.5">{detailItem.paired_ulospedia.claim_id}</div>
                        </div>
                        <div className="px-3.5 py-2.5">
                          <div className="text-[11px] text-[#788596]">Judul Sumber</div>
                          <div className="text-[#263445] font-medium mt-0.5">{detailItem.paired_ulospedia.source_title}</div>
                        </div>
                        <div className="px-3.5 py-2.5">
                          <div className="text-[11px] text-[#788596]">Tipe Sumber &amp; Lokasi Baris/Halaman</div>
                          <div className="text-[#263445] mt-0.5">
                            {detailItem.paired_ulospedia.source_type}
                            {detailItem.paired_ulospedia.page_or_line ? ` • ${detailItem.paired_ulospedia.page_or_line}` : ''}
                          </div>
                        </div>
                        <div className="px-3.5 py-2.5">
                          <div className="text-[11px] text-[#788596]">Locator Asli</div>
                          <div className="font-mono text-[11px] text-[#546476] break-all mt-0.5">
                            {detailItem.paired_ulospedia.source_locator}
                          </div>
                        </div>
                        <div className="px-3.5 py-2.5">
                          <div className="text-[11px] text-[#788596]">Dasar Pencocokan 1:1</div>
                          <div className="text-[#263445] mt-0.5">
                            {detailItem.pair_match_type === 'exact_ulos_type'
                              ? 'Cocok langsung berdasarkan jenis ulos (metadata)'
                              : 'Konteks umum Ulospedia (menunggu klaim spesifik jenis ulos)'}
                          </div>
                        </div>
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="rounded-xl border border-[#E7EBF0] bg-[#FAFBFD] p-5 text-xs text-[#788596]">
                    Belum ada klaim budaya Ulospedia yang tersinkronisasi untuk desain ini.
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Modal Pratinjau PDF Langsung */}
      {previewPdfId && (
        <div
          className="fixed inset-0 z-[60] bg-[#233B59]/45 flex items-center justify-center p-4 sm:p-6"
          onClick={() => setPreviewPdfId(null)}
        >
          <div
            className="bg-white border border-[#E7EBF0] rounded-2xl shadow-xl w-full max-w-5xl h-[88vh] flex flex-col overflow-hidden"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="px-5 py-3.5 border-b border-[#E7EBF0] bg-[#FAFBFD] flex flex-wrap items-center justify-between gap-3">
              <div className="min-w-0">
                <h3 className="text-sm font-semibold text-[#263445]">Pratinjau Lembar Pola Kerja (PDF)</h3>
                <p className="text-[11px] font-mono text-[#788596] truncate">{previewPdfId}</p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <a
                  href={`/api/pattern-sheets/${encodeURIComponent(previewPdfId)}/preview`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="btn-outline py-1.5 px-3 text-xs"
                >
                  <ExternalLink className="w-3.5 h-3.5" /> Buka di Tab Baru
                </a>
                <a
                  href={`/api/pattern-sheets/${encodeURIComponent(previewPdfId)}/download`}
                  className="btn-primary py-1.5 px-3 text-xs"
                >
                  <Download className="w-3.5 h-3.5" /> Unduh PDF
                </a>
                <button
                  type="button"
                  onClick={() => setPreviewPdfId(null)}
                  className="p-1.5 rounded-lg border border-[#E7EBF0] text-[#788596] hover:text-[#263445] hover:bg-white"
                  aria-label="Tutup pratinjau PDF"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
            </div>
            <div className="flex-1 bg-[#F1F4F8]">
              <iframe
                title={`Pratinjau ${previewPdfId}`}
                src={`/api/pattern-sheets/${encodeURIComponent(previewPdfId)}/preview`}
                className="w-full h-full border-0"
              />
            </div>
          </div>
        </div>
      )}

      <footer className="w-full bg-white border-t border-[#E7EBF0] py-4 px-5 sm:px-8 lg:px-10 flex flex-wrap items-center justify-between gap-2 text-xs text-[#788596]">
        <span>UlosGraph — Pengetahuan Visual &amp; Budaya DiTenun</span>
        <span>Data visual &amp; klaim budaya bersumber langsung dari DuckDB &amp; Oxigraph</span>
      </footer>
    </div>
  );
}
