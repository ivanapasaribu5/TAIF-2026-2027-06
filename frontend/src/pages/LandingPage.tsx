import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { BookOpen, ChevronDown, ChevronUp, Download, Eye, Layers, RefreshCw, Search, Sparkles, X } from 'lucide-react';
import { api } from '../services/api';
import { EmptyState, ErrorBanner, LoadingSpinner, StatusBadge } from '../components/UI';

export function LandingPage() {
  const [search, setSearch] = useState('');
  const [ulosFilter, setUlosFilter] = useState('all');
  const [detailItem, setDetailItem] = useState<any | null>(null);
  const [showCharacteristics, setShowCharacteristics] = useState(true);

  const { data, isLoading, error } = useQuery({
    queryKey: ['public-showcase', ulosFilter, search],
    queryFn: () => api.publicShowcase({ ulos_type: ulosFilter, search }),
    refetchInterval: (query) => (query.state.data?.auto_sync?.state === 'running' ? 4000 : 25000),
  });

  const items: any[] = data?.items || [];
  const ulosTypes: string[] = data?.ulos_types || [];
  const characteristics: any[] = data?.modullidi_characteristics || [];
  const inventory = data?.modullidi_inventory;
  const autoSync = data?.auto_sync;
  const supportedModes: Record<string, string> = data?.modullidi_supported_modes || {};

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
                Katalog Visual ModulLidi & Referensi Budaya Ulospedia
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
              Visualisasi Output ModulLidi & Referensi Budaya Ulospedia
            </h1>
            <p className="text-sm text-[#788596] max-w-4xl leading-relaxed">
              Setiap kartu menampilkan hasil ekstraksi fitur visual aktual (S1–S5, C1–C4, grid & lajur) dari{' '}
              <b>ModulLidi</b> yang dipasangkan secara <b>1-ke-1</b> dengan satu entri budaya terkait dari{' '}
              <b>Ulospedia</b>. Klik <b>Lihat Detail</b> untuk meninjau data asli keduanya secara lengkap.
            </p>
          </div>

          {/* Auto-Sync & Metadata Overview Strip */}
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-5 gap-3 pt-1">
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
                {data?.modullidi_palette_count ?? 35} <span className="text-[11px] font-normal text-[#788596]">(C001–C035)</span>
              </div>
            </div>
            <div className="rounded-xl border border-[#E7EBF0] bg-[#FAFBFD] px-3.5 py-2.5 text-xs">
              <div className="text-[11px] text-[#788596]">Karakteristik & Mode Lidi</div>
              <div className="text-base font-semibold text-[#263445] mt-0.5">
                {characteristics.length} ulos • {Object.keys(supportedModes).length || 4} mode
              </div>
            </div>
            <div className="rounded-xl border border-[#E7EBF0] bg-[#FAFBFD] px-3.5 py-2.5 text-xs">
              <div className="text-[11px] text-[#788596]">Klaim Budaya Ulospedia</div>
              <div className="text-base font-semibold text-[#39877F] mt-0.5">
                {data?.ulospedia_claims_total ?? 0} entri
              </div>
            </div>
            <div className="rounded-xl border border-[#E7EBF0] bg-[#FAFBFD] px-3.5 py-2.5 text-xs col-span-2 sm:col-span-4 lg:col-span-1">
              <div className="text-[11px] text-[#788596] flex items-center gap-1">
                <RefreshCw className={`w-3 h-3 ${autoSync?.state === 'running' ? 'animate-spin text-[#39877F]' : 'text-[#788596]'}`} />
                Sinkronisasi Otomatis
              </div>
              <div className="text-xs font-semibold text-[#263445] mt-1 truncate">
                {autoSync?.state === 'running'
                  ? `Menyinkronkan (${autoSync.extracted_new || 0} baru)...`
                  : autoSync?.state === 'completed'
                    ? 'Aktif & Tersinkronisasi'
                    : 'Otomatis Aktif'}
              </div>
            </div>
          </div>

          {autoSync?.state === 'running' && (
            <div className="rounded-xl border border-[#C6E6DA] bg-[#EDF7F3] px-4 py-2.5 text-xs text-[#263445] flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <RefreshCw className="w-3.5 h-3.5 animate-spin text-[#39877F]" />
                <span>
                  <b>Sinkronisasi otomatis ModulLidi & Ulospedia berjalan di latar belakang</b>
                  {autoSync.current_file ? ` — memproses ${autoSync.current_file}` : ''}
                </span>
              </div>
              <span className="font-mono text-[11px] text-[#39866D]">
                {autoSync.extracted_new || 0} baru • {autoSync.skipped_existing || 0} dilewati
              </span>
            </div>
          )}

          {/* Clean Full-Width Search & Filter Row */}
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 pt-1">
            <div className="search-box md:max-w-md">
              <Search className="w-4 h-4 text-[#788596] shrink-0" />
              <input
                type="text"
                placeholder="Cari Design ID atau jenis ulos..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>

            <div className="flex items-center gap-1.5 flex-wrap text-xs">
              <button
                onClick={() => setUlosFilter('all')}
                className={`px-3.5 py-2 rounded-lg border font-medium transition-colors ${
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
                  className={`px-3.5 py-2 rounded-lg border font-medium transition-colors ${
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

          {/* ModulLidi Characteristics Metadata Section */}
          {characteristics.length > 0 && (
            <div className="rounded-xl border border-[#E7EBF0] bg-[#FAFBFD] overflow-hidden">
              <button
                type="button"
                onClick={() => setShowCharacteristics((v) => !v)}
                className="w-full px-4 py-3 flex items-center justify-between text-left hover:bg-[#F3F6FA] transition-colors"
              >
                <div className="flex items-center gap-2 text-xs font-semibold text-[#233B59]">
                  <Sparkles className="w-4 h-4 text-[#39877F]" />
                  <span>Metadata Karakteristik Visual Ulos (ModulLidi: Harungguan, Sadum, Puca)</span>
                </div>
                {showCharacteristics ? (
                  <ChevronUp className="w-4 h-4 text-[#788596]" />
                ) : (
                  <ChevronDown className="w-4 h-4 text-[#788596]" />
                )}
              </button>
              {showCharacteristics && (
                <div className="p-4 pt-1 grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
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
              )}
            </div>
          )}
        </div>
      </section>

      {/* Full-Width Paired Showcase */}
      <main className="flex-1 w-full px-5 sm:px-8 lg:px-10 py-8">
        {isLoading ? (
          <LoadingSpinner label="Memuat hasil ekstraksi ModulLidi & pasangan Ulospedia..." />
        ) : error ? (
          <ErrorBanner message={(error as Error).message} />
        ) : items.length === 0 ? (
          <EmptyState
            title="Belum Ada Output Terekstraksi untuk Ditampilkan"
            description="Data katalog akan tampil otomatis setelah proses ekstraksi ModulLidi dan sinkronisasi Ulospedia selesai dijalankan."
          />
        ) : (
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
            {items.map((item) => (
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
                        Grid: {item.grid.cols}×{item.grid.rows}
                      </div>
                    </div>
                    <StatusBadge status={item.recoverability_status} />
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-12 gap-4 items-center">
                    <div className="sm:col-span-5 bg-[#F7F8FA] border border-[#E7EBF0] rounded-lg p-3 flex items-center justify-center h-44">
                      <img
                        src={item.image_url}
                        alt={item.design_id}
                        className="max-h-36 max-w-full object-contain rounded"
                      />
                    </div>

                    <div className="sm:col-span-7 space-y-3 text-xs">
                      <div className="grid grid-cols-3 gap-2">
                        <div className="p-2.5 rounded-lg bg-[#F7F8FA] border border-[#E7EBF0]">
                          <div className="text-[11px] text-[#788596]">S1 Density</div>
                          <div className="font-semibold text-[#263445] mt-0.5">{Number(item.features.S1).toFixed(3)}</div>
                        </div>
                        <div className="p-2.5 rounded-lg bg-[#F7F8FA] border border-[#E7EBF0]">
                          <div className="text-[11px] text-[#788596]">Lajur / Motif</div>
                          <div className="font-semibold text-[#263445] mt-0.5">
                            {item.bands_count} / {item.motifs_count}
                          </div>
                        </div>
                        <div className="p-2.5 rounded-lg bg-[#F7F8FA] border border-[#E7EBF0]">
                          <div className="text-[11px] text-[#788596]">C4 ΔE00</div>
                          <div className="font-semibold text-[#263445] mt-0.5">
                            {Number(item.features.C4_contrast).toFixed(1)}
                          </div>
                        </div>
                      </div>

                      <div>
                        <div className="text-[11px] text-[#788596] mb-1.5">Palet & Kandidat Digital (C001–C035)</div>
                        <div className="flex flex-wrap gap-1.5">
                          {(item.palette || []).slice(0, 4).map((c: any, idx: number) => (
                            <span
                              key={idx}
                              className="inline-flex items-center gap-1.5 px-2 py-1 rounded border border-[#E7EBF0] bg-white text-[11px]"
                            >
                              <span
                                className="w-3 h-3 rounded-sm border border-[#E7EBF0]"
                                style={{ backgroundColor: c.hex }}
                              />
                              <span className="font-mono">{c.hex}</span>
                              {c.top_candidate && (
                                <span className="text-[#39877F] font-mono">≈{c.top_candidate}</span>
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
                          <a
                            href={`/api/pattern-sheets/${encodeURIComponent(item.pattern_sheet_id)}/download`}
                            className="btn-outline py-1.5 px-3 text-xs"
                          >
                            <Download className="w-3.5 h-3.5" /> PDF
                          </a>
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
        )}
      </main>

      {/* Detail Modal: Data Asli ModulLidi & Ulospedia */}
      {detailItem && (
        <div
          className="fixed inset-0 z-50 bg-[#233B59]/35 flex items-center justify-center p-4 sm:p-6"
          onClick={() => setDetailItem(null)}
        >
          <div
            className="bg-white border border-[#E7EBF0] rounded-2xl shadow-xl w-full max-w-5xl max-h-[90vh] flex flex-col overflow-hidden animate-fade-slide-up"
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
                  Detail Data Asli — ModulLidi ({detailItem.ulos_type}) & Pasangan Ulospedia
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
                    <a
                      href={`/api/pattern-sheets/${encodeURIComponent(detailItem.pattern_sheet_id)}/download`}
                      className="btn-outline py-1 px-2.5 text-xs"
                    >
                      <Download className="w-3.5 h-3.5" /> Unduh PDF Lembar Pola
                    </a>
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
                    Identitas & Metadata Citra
                  </div>
                  <div className="grid grid-cols-2 divide-y divide-[#E7EBF0]">
                    <div className="px-3.5 py-2 text-[#788596]">Design ID</div>
                    <div className="px-3.5 py-2 font-mono text-[#263445]">{detailItem.design_id}</div>
                    <div className="px-3.5 py-2 text-[#788596]">Profile ID</div>
                    <div className="px-3.5 py-2 font-mono text-[#263445] break-all">{detailItem.profile_id}</div>
                    <div className="px-3.5 py-2 text-[#788596]">Jenis Ulos / Fungsi Asal</div>
                    <div className="px-3.5 py-2 text-[#263445] font-medium">
                      {detailItem.ulos_type} • {detailItem.origin_function}
                    </div>
                    <div className="px-3.5 py-2 text-[#788596]">Format & Dimensi Asli</div>
                    <div className="px-3.5 py-2 text-[#263445]">
                      {detailItem.image_format} ({detailItem.dimensions?.[0]} × {detailItem.dimensions?.[1]} px, {detailItem.orientation})
                    </div>
                    <div className="px-3.5 py-2 text-[#788596]">Grid Digital & Keseragaman</div>
                    <div className="px-3.5 py-2 text-[#263445]">
                      {detailItem.grid.cols} kolom × {detailItem.grid.rows} baris ({(detailItem.grid.uniformity * 100).toFixed(1)}%)
                    </div>
                    <div className="px-3.5 py-2 text-[#788596]">SHA-256</div>
                    <div className="px-3.5 py-2 font-mono text-[11px] text-[#546476] break-all">{detailItem.sha256}</div>
                  </div>
                </div>

                {/* Structural & Color Features */}
                <div className="rounded-xl border border-[#E7EBF0] overflow-hidden text-xs">
                  <div className="bg-[#F7F8FA] px-3.5 py-2 font-semibold text-[#263445] border-b border-[#E7EBF0]">
                    Hasil Ekstraksi Fitur Visual (S1–S5 & C2/C4)
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 p-3.5">
                    {[
                      ['S1 Density', Number(detailItem.features.S1).toFixed(4)],
                      ['S2 Thickness', Number(detailItem.features.S2).toFixed(4)],
                      ['S3 Periodicity', Number(detailItem.features.S3).toFixed(4)],
                      ['S4 Fragmentation', Number(detailItem.features.S4).toFixed(4)],
                      ['S5 Row Activity', Number(detailItem.features.S5).toFixed(4)],
                      ['C2 Dominan', String(detailItem.features.C2_dominant)],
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

                {/* Palette Table */}
                <div className="rounded-xl border border-[#E7EBF0] overflow-hidden text-xs">
                  <div className="bg-[#F7F8FA] px-3.5 py-2 font-semibold text-[#263445] border-b border-[#E7EBF0]">
                    Palet Warna & Kandidat Kode Digital ModulLidi (C001–C035)
                  </div>
                  <table className="w-full text-left">
                    <thead className="border-b border-[#E7EBF0] text-[#788596]">
                      <tr>
                        <th className="py-2 px-3.5 font-medium">Warna</th>
                        <th className="py-2 px-3 font-medium">Peran</th>
                        <th className="py-2 px-3 font-medium">Luas</th>
                        <th className="py-2 px-3.5 font-medium">Kandidat Digital</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E7EBF0]">
                      {(detailItem.palette || []).map((c: any, idx: number) => (
                        <tr key={idx}>
                          <td className="py-2 px-3.5 flex items-center gap-2">
                            <span className="w-4 h-4 rounded border border-[#E7EBF0]" style={{ backgroundColor: c.hex }} />
                            <span className="font-mono">{c.hex}</span>
                          </td>
                          <td className="py-2 px-3 capitalize">{c.role}</td>
                          <td className="py-2 px-3">{(c.area_ratio * 100).toFixed(2)}%</td>
                          <td className="py-2 px-3.5 font-mono text-[#39877F]">{c.top_candidate || '-'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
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
                        Provenance & Sumber Asli Ulospedia
                      </div>
                      <div className="divide-y divide-[#E7EBF0]">
                        <div className="px-3.5 py-2.5">
                          <div className="text-[11px] text-[#788596]">Claim ID</div>
                          <div className="font-mono text-[#263445] mt-0.5">{detailItem.paired_ulospedia.claim_id}</div>
                        </div>
                        <div className="px-3.5 py-2.5">
                          <div className="text-[11px] text-[#788596]">Judul Sumber</div>
                          <div className="text-[#263445] font-medium mt-0.5">{detailItem.paired_ulospedia.source_title}</div>
                        </div>
                        <div className="px-3.5 py-2.5">
                          <div className="text-[11px] text-[#788596]">Tipe Sumber & Lokasi Baris/Halaman</div>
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

      <footer className="w-full bg-white border-t border-[#E7EBF0] py-4 px-5 sm:px-8 lg:px-10 flex flex-wrap items-center justify-between gap-2 text-xs text-[#788596]">
        <span>UlosGraph — DiTenun Visual & Cultural Knowledge</span>
        <span>Data visual & klaim budaya bersumber langsung dari DuckDB & Oxigraph</span>
      </footer>
    </div>
  );
}
