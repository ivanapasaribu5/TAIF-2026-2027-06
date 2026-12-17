import React, { useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api } from '../services/api';
import { EmptyState, ErrorBanner, LoadingSpinner, PageHeader, StatusBadge } from '../components/UI';

const ZONE_COLORS: Record<string, string> = {
  rambu_atas: '#B8A400',
  rambu_bawah: '#B8A400',
  ujung_atas: '#2F5BD3',
  ujung_bawah: '#2F5BD3',
  pinggir_kiri: '#2E9E4F',
  pinggir_kanan: '#2E9E4F',
  badan: '#B23AB2',
};

const lidiColor = (k: number) => `hsl(${(k * 94) % 360} 70% 48%)`;

function LidiRows({ rows, seq, labelPrefix }: { rows: string[]; seq: (number | null)[]; labelPrefix: (i: number) => string }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const cols = rows[0]?.length || 0;
  const cell = Math.max(1, Math.min(14, Math.floor(900 / Math.max(1, cols))));
  const labelW = cell >= 8 ? 64 : 16;

  useEffect(() => {
    const cv = ref.current;
    if (!cv) return;
    const ctx = cv.getContext('2d');
    if (!ctx) return;
    ctx.fillStyle = '#fff';
    ctx.fillRect(0, 0, cv.width, cv.height);
    rows.forEach((bits, r) => {
      const y = r * cell;
      const k = seq[r];
      if (k != null) {
        ctx.fillStyle = lidiColor(k);
        ctx.fillRect(2, y, 10, cell - (cell > 3 ? 1 : 0));
      }
      if (cell >= 8) {
        ctx.fillStyle = '#263445';
        ctx.font = `${Math.min(11, cell - 1)}px ui-monospace, monospace`;
        ctx.textBaseline = 'middle';
        ctx.fillText(labelPrefix(r), 15, y + cell / 2);
      }
      ctx.fillStyle = '#1F2937';
      for (let c = 0; c < bits.length; c++) {
        if (bits[c] === '1') ctx.fillRect(labelW + c * cell, y, cell, cell);
      }
    });
    if (cell >= 4) {
      ctx.strokeStyle = '#D1D5DB';
      ctx.lineWidth = 0.5;
      for (let r = 0; r <= rows.length; r++) {
        ctx.beginPath();
        ctx.moveTo(labelW, r * cell + 0.25);
        ctx.lineTo(labelW + cols * cell, r * cell + 0.25);
        ctx.stroke();
      }
      for (let c = 0; c <= cols; c++) {
        ctx.beginPath();
        ctx.moveTo(labelW + c * cell + 0.25, 0);
        ctx.lineTo(labelW + c * cell + 0.25, rows.length * cell);
        ctx.stroke();
      }
    }
  }, [rows, seq, cell, cols, labelW, labelPrefix]);

  return (
    <div className="overflow-auto max-h-[420px] border border-[#E7EBF0] rounded bg-white">
      <canvas ref={ref} width={labelW + cols * cell + 1} height={rows.length * cell + 1} />
    </div>
  );
}

function LidiPanel({ lidi }: { lidi: any }) {
  if (!lidi) {
    return (
      <div className="card p-4 text-xs text-[#788596]">
        Profil ini belum memiliki data lidi. Ekstrak ulang gambar untuk menghasilkannya.
      </div>
    );
  }
  const isMatch = lidi.method === 'manifest_match';
  const used = new Set<number>(lidi.sequence);
  const sourceIds = Object.keys(lidi.lidi_patterns || {}).map(Number).sort((a, b) => a - b);
  const stat = (label: string, value: React.ReactNode) => (
    <div className="rounded-lg border border-[#E7EBF0] px-3 py-2">
      <div className="text-[10px] text-[#788596]">{label}</div>
      <div className="text-sm font-semibold text-[#263445]">{value}</div>
    </div>
  );

  return (
    <div className="card p-4 space-y-4 text-xs">
      <div className="flex items-center justify-between">
        <h3 className="font-semibold text-[#263445]">Penggunaan Lidi</h3>
        <span className="text-[11px] text-[#788596]">
          Metode:{' '}
          <b className="text-[#263445]">
            {isMatch ? 'Pencocokan manifest DiTenun' : 'Pola baris unik'}
          </b>
        </span>
      </div>

      {lidi.grid_status === 'not_recoverable' && (
        <div className="rounded-lg border border-[#F2C4C4] bg-[#FDF1F1] p-2.5 text-[#9B3B3B]">
          Kotak-kotak (grid) gambar ini tidak dapat dipulihkan, sehingga pola lidi di bawah tidak akurat dan bisa
          berbeda dari desain. Biasanya terjadi pada gambar yang sudah dikompres atau diperkecil (misalnya dikirim
          lewat WhatsApp). Gunakan file PNG asli hasil unduhan Modul Lidi/Pewarnaan.
        </div>
      )}

      {lidi.binarization === 'warna_dasar_lungsin' && (
        <p className="text-[11px] text-[#788596]">
          Gambar berwarna diubah ke hitam-putih: warna dasar tiap benang lungsin (kolom searah panjang kain) menjadi
          putih, warna motif menjadi hitam.
        </p>
      )}

      <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
        {stat('Baris (pengangkatan)', lidi.n_rows)}
        {stat('Lidi unik', isMatch ? `${lidi.n_unique_lidi} dari ${lidi.n_source_lidi}` : lidi.n_unique_lidi)}
        {stat('Pola cermin', lidi.mirror ? 'Ya' : 'Tidak')}
        {isMatch
          ? stat('Verifikasi', lidi.verified_render ? 'Render identik' : `Confidence ${lidi.confidence}`)
          : stat('Pakai ulang', `${((lidi.reuse_ratio || 0) * 100).toFixed(1)}%`)}
      </div>

      {lidi.expected && (
        <div
          className={`rounded-lg border p-2.5 ${
            lidi.exact_match ? 'border-[#C6E6DA] bg-[#EDF7F3]' : 'border-[#F0D9B5] bg-[#FDF6EC]'
          }`}
        >
          Urutan lidi DiTenun: <span className="font-mono">{lidi.expected.join(', ')}</span> →{' '}
          <b>{lidi.exact_match ? 'cocok (render identik)' : `kecocokan ${(lidi.match_rate * 100).toFixed(0)}%`}</b>
        </div>
      )}

      <div className="space-y-1.5">
        <div className="font-medium text-[#263445]">Urutan lidi per baris</div>
        <div className="flex flex-wrap gap-1 max-h-32 overflow-y-auto">
          {lidi.sequence.map((k: number, i: number) => (
            <span
              key={i}
              title={`Baris ${i + 1}: L${k}${
                lidi.equivalent_lidi?.[i]?.length > 1 ? ` (setara: ${lidi.equivalent_lidi[i].map((x: number) => 'L' + x).join(', ')})` : ''
              }`}
              className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 font-mono text-[10px] text-white"
              style={{ backgroundColor: lidiColor(k) }}
            >
              L{k}
            </span>
          ))}
        </div>
      </div>

      <div className="space-y-1.5">
        <div className="font-medium text-[#263445]">Pemakaian per lidi</div>
        <div className="flex flex-wrap gap-2">
          {Object.entries(lidi.usage as Record<string, number>)
            .sort((a, b) => b[1] - a[1])
            .slice(0, 40)
            .map(([k, n]) => (
              <span key={k} className="inline-flex items-center gap-1">
                <span className="w-2.5 h-2.5 rounded-sm" style={{ backgroundColor: lidiColor(Number(k.slice(1))) }} />
                <span className="font-mono">{k}</span>
                <span className="text-[#788596]">×{n}</span>
              </span>
            ))}
        </div>
      </div>

      {isMatch && sourceIds.length > 0 && (
        <div className="space-y-1.5">
          <div className="font-medium text-[#263445]">
            Lidi sumber ({lidi.source_image}) — {used.size} dari {sourceIds.length} dipakai
          </div>
          <LidiRows
            rows={sourceIds.map((k) => lidi.lidi_patterns[String(k)])}
            seq={sourceIds.map((k) => (used.has(k) ? k : null))}
            labelPrefix={(i) => `L${sourceIds[i]}`}
          />
        </div>
      )}

      {lidi.row_patterns?.length > 0 && (
        <div className="space-y-1.5">
          <div className="font-medium text-[#263445]">
            Pola angkat per baris (hitam = benang diangkat){lidi.binarization === 'warna_dasar_lungsin' ? ' — versi hitam-putih dari desain berwarna' : ''}
          </div>
          <LidiRows rows={lidi.row_patterns} seq={lidi.sequence} labelPrefix={(i) => `L${lidi.sequence[i]}`} />
        </div>
      )}
    </div>
  );
}

export function InspectorPage() {
  const [searchParams] = useSearchParams();
  const [selectedProfileId, setSelectedProfileId] = useState(searchParams.get('profile') || '');
  const [layers, setLayers] = useState({
    original: true,
    zones: true,
    fabricBbox: true,
    recoveredGrid: true,
    bands: false,
    motifs: false,
    digitalGrid: false,
  });
  const [selectedItem, setSelectedItem] = useState<{ kind: string; data: any } | null>(null);

  const { data: profilesList, isLoading: loadingList } = useQuery({
    queryKey: ['profiles-list'],
    queryFn: () => api.listProfiles(),
  });

  useEffect(() => {
    if (!selectedProfileId && profilesList?.items?.length > 0) {
      setSelectedProfileId(profilesList.items[0].profile_id);
    }
  }, [profilesList, selectedProfileId]);

  const { data: profile, isLoading: loadingProfile, error } = useQuery({
    queryKey: ['profile', selectedProfileId],
    queryFn: () => api.getProfile(selectedProfileId),
    enabled: !!selectedProfileId,
  });

  const { data: gridData } = useQuery({
    queryKey: ['profile-grid', selectedProfileId],
    queryFn: () => api.getProfileGrid(selectedProfileId),
    enabled: !!selectedProfileId,
  });

  if (loadingList) return <LoadingSpinner />;
  const items: any[] = profilesList?.items || [];
  if (items.length === 0) {
    return (
      <div className="space-y-6">
        <PageHeader title="Image Inspector" description="Inspeksi visual hasil ekstraksi dengan overlay koordinat komputasi nyata." />
        <EmptyState
          title="Belum Ada Feature Profile untuk Diinspeksi"
          description="Jalankan ekstraksi gambar terlebih dahulu agar overlay batas kain, grid, lajur, dan motif dapat ditampilkan."
        />
      </div>
    );
  }

  const w = profile?.image_metadata?.width || 100;
  const h = profile?.image_metadata?.height || 100;
  const gr = profile?.grid_reference;
  const uncertainSet = new Set<string>(
    (gridData?.uncertain_cells || []).map(([r, c]: [number, number]) => `${r},${c}`)
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="Image Inspector"
        description="Overlay batas kain, grid 10×10, lajur, motif, dan sel ragu langsung dari koordinat hasil komputasi."
        actions={
          <select
            className="input-base w-72"
            value={selectedProfileId}
            onChange={(e) => {
              setSelectedProfileId(e.target.value);
              setSelectedItem(null);
            }}
          >
            {items.map((p) => (
              <option key={p.profile_id} value={p.profile_id}>
                {p.design_id} — {p.ulos_type} (v{p.version})
              </option>
            ))}
          </select>
        }
      />

      {error && <ErrorBanner message={(error as Error).message} />}
      {loadingProfile || !profile ? (
        <LoadingSpinner />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
          {/* Canvas & Controls */}
          <div className="lg:col-span-3 space-y-4">
            {/* Layer toggles */}
            <div className="card p-3 flex flex-wrap items-center gap-3 text-xs">
              {(
                [
                  ['original', 'Original Image'],
                  ['zones', 'Pembagian Kain'],
                  ['fabricBbox', 'Batas Kain'],
                  ['recoveredGrid', 'Recovered Grid'],
                  ['bands', 'Textile Bands (Lajur)'],
                  ['motifs', 'Motif Components'],
                  ['digitalGrid', 'Digital Grid'],
                ] as const
              ).map(([key, label]) => (
                <label key={key} className="inline-flex items-center gap-1.5 cursor-pointer select-none">
                  <input
                    type="checkbox"
                    checked={layers[key]}
                    onChange={(e) => setLayers({ ...layers, [key]: e.target.checked })}
                    className="rounded border-[#E7EBF0] text-[#233B59]"
                  />
                  <span className="text-[#263445] font-medium">{label}</span>
                </label>
              ))}
            </div>

            {/* Interactive SVG Overlay */}
            <div className="card p-4 bg-[#F7F8FA] overflow-auto flex justify-center">
              <svg
                viewBox={`0 0 ${w} ${h}`}
                className="max-w-full max-h-[560px] border border-[#E7EBF0] bg-white rounded"
                style={{ width: Math.min(820, Math.max(360, w * 2)) }}
              >
                {layers.original && (
                  <image
                    href={`/api/designs/${encodeURIComponent(profile.design_id)}/image`}
                    x={0}
                    y={0}
                    width={w}
                    height={h}
                    preserveAspectRatio="none"
                  />
                )}

                {/* Digital Grid Layer */}
                {layers.digitalGrid && gridData && gr && (
                  <g opacity={layers.original ? 0.65 : 1}>
                    {gridData.color_index_grid.map((row: number[], rIdx: number) =>
                      row.map((cIdx: number, colIdx: number) => {
                        const pal = gridData.palette[cIdx];
                        const [fx, fy] = gr.fabric_bbox;
                        return (
                          <rect
                            key={`dg-${rIdx}-${colIdx}`}
                            x={fx + colIdx * gr.cell_width_px}
                            y={fy + rIdx * gr.cell_height_px}
                            width={gr.cell_width_px}
                            height={gr.cell_height_px}
                            fill={pal?.hex || '#E7EBF0'}
                          />
                        );
                      })
                    )}
                  </g>
                )}

                {/* Recovered Grid Lines & Uncertain Cells */}
                {layers.recoveredGrid && gr && (
                  <g>
                    {Array.from({ length: gr.rows + 1 }).map((_, r) => {
                      const y = gr.fabric_bbox[1] + r * gr.cell_height_px;
                      return (
                        <line
                          key={`hr-${r}`}
                          x1={gr.fabric_bbox[0]}
                          y1={y}
                          x2={gr.fabric_bbox[0] + gr.fabric_bbox[2]}
                          y2={y}
                          stroke="#7198BB"
                          strokeWidth={0.5}
                          strokeOpacity={0.55}
                        />
                      );
                    })}
                    {Array.from({ length: gr.cols + 1 }).map((_, c) => {
                      const x = gr.fabric_bbox[0] + c * gr.cell_width_px;
                      return (
                        <line
                          key={`vc-${c}`}
                          x1={x}
                          y1={gr.fabric_bbox[1]}
                          x2={x}
                          y2={gr.fabric_bbox[1] + gr.fabric_bbox[3]}
                          stroke="#7198BB"
                          strokeWidth={0.5}
                          strokeOpacity={0.55}
                        />
                      );
                    })}
                    {Array.from(uncertainSet).map((key) => {
                      const [r, c] = key.split(',').map(Number);
                      return (
                        <rect
                          key={`u-${key}`}
                          x={gr.fabric_bbox[0] + c * gr.cell_width_px}
                          y={gr.fabric_bbox[1] + r * gr.cell_height_px}
                          width={gr.cell_width_px}
                          height={gr.cell_height_px}
                          fill="#C45E5E"
                          fillOpacity={0.45}
                        />
                      );
                    })}
                  </g>
                )}

                {/* Fabric Bounding Box */}
                {layers.fabricBbox && gr && (
                  <rect
                    x={gr.fabric_bbox[0]}
                    y={gr.fabric_bbox[1]}
                    width={gr.fabric_bbox[2]}
                    height={gr.fabric_bbox[3]}
                    fill="none"
                    stroke="#233B59"
                    strokeWidth={2}
                  />
                )}

                {/* Fabric Zones (Pembagian Kain) */}
                {layers.zones &&
                  (profile.fabric_zones || []).map((z: any) => {
                    const color = ZONE_COLORS[z.zone_id] || '#263445';
                    const [zx, zy, zw, zh] = z.pixel_bbox;
                    const fs = Math.max(8, Math.min(w, h) * 0.035);
                    return (
                      <g
                        key={z.zone_id}
                        className="cursor-pointer"
                        onClick={() => setSelectedItem({ kind: 'Pembagian Kain', data: z })}
                      >
                        <rect
                          x={zx}
                          y={zy}
                          width={zw}
                          height={zh}
                          fill={color}
                          fillOpacity={selectedItem?.data?.zone_id === z.zone_id ? 0.35 : 0.15}
                          stroke={color}
                          strokeWidth={Math.max(1.5, Math.min(w, h) * 0.004)}
                        />
                        <text
                          x={zx + zw / 2}
                          y={zy + zh / 2}
                          textAnchor="middle"
                          dominantBaseline="middle"
                          fontSize={fs}
                          fontWeight={700}
                          fill="#fff"
                          stroke="#000"
                          strokeWidth={fs * 0.12}
                          paintOrder="stroke"
                          transform={zh > zw * 1.5 && zw < fs * 6 ? `rotate(-90 ${zx + zw / 2} ${zy + zh / 2})` : undefined}
                        >
                          {z.label}
                        </text>
                      </g>
                    );
                  })}

                {/* Textile Bands (Lajur) */}
                {layers.bands &&
                  profile.textile_bands.map((b: any) => (
                    <g
                      key={b.band_id}
                      className="cursor-pointer"
                      onClick={() => setSelectedItem({ kind: 'Textile Band (Lajur)', data: b })}
                    >
                      <rect
                        x={b.pixel_bbox[0]}
                        y={b.pixel_bbox[1]}
                        width={b.pixel_bbox[2]}
                        height={b.pixel_bbox[3]}
                        fill="#39877F"
                        fillOpacity={selectedItem?.data?.band_id === b.band_id ? 0.22 : 0.06}
                        stroke="#39877F"
                        strokeWidth={1.5}
                      />
                    </g>
                  ))}

                {/* Motif Components */}
                {layers.motifs &&
                  profile.motifs.slice(0, 120).map((m: any) => (
                    <rect
                      key={m.motif_id}
                      x={m.pixel_bbox[0]}
                      y={m.pixel_bbox[1]}
                      width={m.pixel_bbox[2]}
                      height={m.pixel_bbox[3]}
                      fill="#C18B43"
                      fillOpacity={selectedItem?.data?.motif_id === m.motif_id ? 0.35 : 0.08}
                      stroke="#C18B43"
                      strokeWidth={1}
                      className="cursor-pointer"
                      onClick={() => setSelectedItem({ kind: 'Motif Component', data: m })}
                    />
                  ))}
              </svg>
            </div>

            <LidiPanel lidi={profile.lidi} />
          </div>

          {/* Right Inspector Panel */}
          <div className="space-y-4">
            <div className="card p-4 space-y-2.5 text-xs">
              <div className="flex items-center justify-between">
                <h3 className="font-semibold text-[#263445]">Ringkasan Grid</h3>
                <StatusBadge status={gr.recoverability_status} />
              </div>
              <div className="grid grid-cols-2 gap-2 text-[#788596]">
                <div>Dimensi Grid: <b className="text-[#263445]">{gr.cols}×{gr.rows}</b></div>
                <div>Sel: <b className="text-[#263445]">{gr.cell_width_px}×{gr.cell_height_px}px</b></div>
                <div>Keseragaman: <b className="text-[#263445]">{(gr.grid_uniformity_score * 100).toFixed(1)}%</b></div>
                <div>Sel Ragu: <b className="text-[#C45E5E]">{(gr.uncertain_cell_ratio * 100).toFixed(2)}%</b></div>
              </div>
              <div className="text-[11px] text-[#788596] pt-1 border-t border-[#E7EBF0]">
                Metode: <span className="font-mono text-[#263445]">{gr.detection_method}</span>
              </div>
            </div>

            <div className="card p-4 space-y-2 text-xs">
              <h3 className="font-semibold text-[#263445]">Pembagian Kain</h3>
              {(profile.fabric_zones || []).length === 0 ? (
                <p className="text-[#788596]">
                  Profil ini belum memiliki data pembagian kain. Ekstrak ulang gambar untuk menghasilkannya.
                </p>
              ) : (
                <div className="space-y-1.5">
                  {profile.fabric_zones.map((z: any) => (
                    <button
                      key={z.zone_id}
                      className="w-full flex items-center justify-between gap-2 text-left hover:bg-[#F7F8FA] rounded px-1"
                      onClick={() => setSelectedItem({ kind: 'Pembagian Kain', data: z })}
                    >
                      <span className="flex items-center gap-2">
                        <span className="w-3 h-3 rounded-sm shrink-0" style={{ backgroundColor: ZONE_COLORS[z.zone_id] }} />
                        <span className="font-medium text-[#263445]">{z.label}</span>
                        {z.method === 'default_ratio' && <span className="text-[10px] text-[#788596]">(perkiraan)</span>}
                      </span>
                      <span className="font-medium">{(z.area_ratio * 100).toFixed(1)}%</span>
                    </button>
                  ))}
                </div>
              )}
            </div>

            <div className="card p-4 space-y-2 text-xs">
              <h3 className="font-semibold text-[#263445]">Swatch Palet ({profile.palette.length})</h3>
              <div className="space-y-1.5 max-h-48 overflow-y-auto">
                {profile.palette.map((c: any) => (
                  <div key={c.color_index} className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span
                        className="w-4 h-4 rounded border border-[#E7EBF0] shrink-0"
                        style={{ backgroundColor: c.hex }}
                      />
                      <span className="font-medium text-[#263445]">{c.name}</span>
                      <span className="font-mono text-[10px] text-[#788596]">{c.hex}</span>
                      <span className="text-[10px] text-[#788596]">({c.role})</span>
                    </div>
                    <span className="font-medium">{(c.area_ratio * 100).toFixed(1)}%</span>
                  </div>
                ))}
              </div>
            </div>

            <div className="card p-4 space-y-2 text-xs">
              <h3 className="font-semibold text-[#263445]">Detail Elemen Terpilih</h3>
              {selectedItem ? (
                <div className="space-y-1">
                  <div className="text-[11px] font-semibold text-[#39877F]">{selectedItem.kind}</div>
                  <pre className="text-[11px] bg-[#F7F8FA] p-2.5 rounded-lg border border-[#E7EBF0] overflow-x-auto">
                    {JSON.stringify(selectedItem.data, null, 2)}
                  </pre>
                </div>
              ) : (
                <p className="text-[#788596]">Klik salah satu zona kain, lajur (hijau teal), atau motif (amber) pada kanvas untuk melihat koordinat dan metriknya.</p>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
