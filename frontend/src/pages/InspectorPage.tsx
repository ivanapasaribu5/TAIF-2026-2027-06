import React, { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api } from '../services/api';
import { EmptyState, ErrorBanner, LoadingSpinner, PageHeader, StatusBadge } from '../components/UI';
import { SearchableSelect } from '../components/SearchableSelect';

const ZONE_COLORS: Record<string, string> = {
  rambu_atas: '#B8A400',
  rambu_bawah: '#B8A400',
  ujung_atas: '#2F5BD3',
  ujung_bawah: '#2F5BD3',
  pinggir_kiri: '#2E9E4F',
  pinggir_kanan: '#2E9E4F',
  badan: '#B23AB2',
};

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
        <PageHeader title="Inspeksi Gambar" description="Inspeksi visual hasil ekstraksi dengan lapisan overlay koordinat komputasi nyata." />
        <EmptyState
          title="Belum Ada Profil Fitur untuk Diinspeksi"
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
        title="Inspeksi Gambar"
        description="Overlay batas kain, grid 10×10, lajur, motif, dan sel ragu langsung dari koordinat hasil komputasi."
        actions={
          <SearchableSelect
            className="w-80"
            placeholder="Cari ID Desain atau jenis ulos..."
            value={selectedProfileId}
            onChange={(val) => {
              setSelectedProfileId(val);
              setSelectedItem(null);
            }}
            options={items.map((p) => ({
              value: p.profile_id,
              label: `${p.design_id} — ${p.ulos_type} (v${p.version})`,
              sublabel: p.profile_id,
            }))}
          />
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
                  ['original', 'Citra Asli'],
                  ['zones', 'Pembagian Kain'],
                  ['fabricBbox', 'Batas Kain'],
                  ['recoveredGrid', 'Grid Terpulihkan'],
                  ['bands', 'Lajur Tekstil'],
                  ['motifs', 'Komponen Motif'],
                  ['digitalGrid', 'Grid Digital'],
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
                          >
                            {pal && <title>{`${pal.color_name || pal.name || '-'} (${pal.hex})`}</title>}
                          </rect>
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
                      <span className="font-medium text-[#263445]">{c.color_name || c.name || '-'}</span>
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
