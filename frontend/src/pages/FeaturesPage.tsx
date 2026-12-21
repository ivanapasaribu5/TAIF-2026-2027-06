import React, { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../services/api';
import { EmptyState, ErrorBanner, LoadingSpinner, PageHeader, StatusBadge } from '../components/UI';
import { SearchableSelect } from '../components/SearchableSelect';

export function FeaturesPage() {
  const [searchParams] = useSearchParams();
  const [selectedProfileId, setSelectedProfileId] = useState(searchParams.get('profile') || '');

  const { data: profilesList, isLoading: loadingList } = useQuery({
    queryKey: ['profiles-list'],
    queryFn: () => api.listProfiles(),
  });

  useEffect(() => {
    if (!selectedProfileId && profilesList?.items?.length > 0) {
      setSelectedProfileId(profilesList.items[0].profile_id);
    }
  }, [profilesList, selectedProfileId]);

  const { data: profile, isLoading, error } = useQuery({
    queryKey: ['profile', selectedProfileId],
    queryFn: () => api.getProfile(selectedProfileId),
    enabled: !!selectedProfileId,
  });

  if (loadingList) return <LoadingSpinner />;
  const items: any[] = profilesList?.items || [];
  if (items.length === 0) {
    return (
      <div className="space-y-6">
        <PageHeader title="Analisis Fitur" description="Analisis fitur struktural (S1–S5) dan warna CIELAB/CIEDE2000 (C1–C4)." />
        <EmptyState
          title="Belum Ada Profil Fitur"
          description="Jalankan ekstraksi gambar terlebih dahulu untuk melihat perhitungan fitur struktural, warna, dan asal-usul data."
        />
      </div>
    );
  }

  const rowChartData = (profile?.row_activity_profile || []).map((v: number, idx: number) => ({
    row: idx + 1,
    density: v,
  }));

  const colorChartData = (profile?.palette || []).map((p: any) => ({
    hex: p.hex,
    label: `${p.color_name || p.name || '-'} (${p.hex})`,
    pct: Number((p.area_ratio * 100).toFixed(2)),
    role: p.role,
  }));

  return (
    <div className="space-y-6">
      <PageHeader
        title="Analisis Fitur"
        description="Rincian terstruktur fitur struktural (S1–S5), warna (C1–C4), formula, parameter, status, dan provenance."
        actions={
          <SearchableSelect
            className="w-80"
            placeholder="Cari ID Desain atau jenis ulos..."
            value={selectedProfileId}
            onChange={(val) => setSelectedProfileId(val)}
            options={items.map((p) => ({
              value: p.profile_id,
              label: `${p.design_id} — ${p.ulos_type} (v${p.version})`,
              sublabel: p.profile_id,
            }))}
          />
        }
      />

      {error && <ErrorBanner message={(error as Error).message} />}
      {isLoading || !profile ? (
        <LoadingSpinner />
      ) : (
        <>
          {/* Original Image Preview & Real Data Summary */}
          <section className="card p-5 grid grid-cols-1 lg:grid-cols-12 gap-5 items-center">
            <div className="lg:col-span-4 bg-[#F7F8FA] border border-[#E7EBF0] rounded-xl p-4 flex flex-col items-center justify-center min-h-[220px]">
              <img
                src={`/api/designs/${encodeURIComponent(profile.design_id)}/image`}
                alt={profile.design_id}
                className="max-h-56 max-w-full object-contain rounded"
              />
              <div className="text-[11px] text-[#788596] mt-2 truncate max-w-full font-mono">
                {profile.image_metadata?.filename || profile.design_id}
              </div>
            </div>

            <div className="lg:col-span-8 space-y-3 text-xs">
              <div className="flex flex-wrap items-start justify-between gap-2 border-b border-[#E7EBF0] pb-3">
                <div>
                  <div className="flex items-center gap-2">
                    <h2 className="text-base font-semibold text-[#263445]">{profile.design_id}</h2>
                    <StatusBadge status={profile.recoverability_status} />
                  </div>
                  <div className="text-[11px] text-[#788596] mt-0.5">
                    Citra Asli &amp; Data Riil Hasil Ekstraksi — Profil <span className="font-mono">{profile.profile_id}</span> (v{profile.version})
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <Link
                    to={`/admin/inspector?profile=${encodeURIComponent(profile.profile_id)}`}
                    className="btn-outline py-1.5 px-2.5 text-xs"
                  >
                    Buka Inspeksi Gambar
                  </Link>
                  <Link
                    to={`/admin/pattern-sheet?design=${encodeURIComponent(profile.design_id)}`}
                    className="btn-outline py-1.5 px-2.5 text-xs"
                  >
                    Lembar Pola PDF
                  </Link>
                </div>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                <div className="rounded-lg border border-[#E7EBF0] bg-[#FAFBFD] p-2.5">
                  <div className="text-[11px] text-[#788596]">Jenis Ulos</div>
                  <div className="font-semibold text-[#263445] mt-0.5">{profile.ulos_type}</div>
                </div>
                <div className="rounded-lg border border-[#E7EBF0] bg-[#FAFBFD] p-2.5">
                  <div className="text-[11px] text-[#788596]">Fungsi / Kelompok</div>
                  <div className="font-semibold text-[#263445] mt-0.5">
                    {profile.origin_function} • Kel. {profile.dataset_group}
                  </div>
                </div>
                <div className="rounded-lg border border-[#E7EBF0] bg-[#FAFBFD] p-2.5">
                  <div className="text-[11px] text-[#788596]">Format &amp; Dimensi Asli</div>
                  <div className="font-semibold text-[#263445] mt-0.5">
                    {profile.image_metadata?.format} ({profile.image_metadata?.width}×{profile.image_metadata?.height} px)
                  </div>
                </div>
                <div className="rounded-lg border border-[#E7EBF0] bg-[#FAFBFD] p-2.5">
                  <div className="text-[11px] text-[#788596]">Jumlah Lidi (Grid)</div>
                  <div className="font-semibold text-[#233B59] mt-0.5">
                    {profile.grid_reference?.rows ?? '-'} baris × {profile.grid_reference?.cols ?? '-'} kolom
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 text-[11px] text-[#546476]">
                <div className="rounded-lg border border-[#E7EBF0] bg-white px-3 py-2">
                  <span className="text-[#788596]">Keseragaman Grid:</span>{' '}
                  <b className="text-[#263445]">
                    {profile.grid_reference?.grid_uniformity_score != null
                      ? `${(profile.grid_reference.grid_uniformity_score * 100).toFixed(1)}%`
                      : '-'}
                  </b>
                </div>
                <div className="rounded-lg border border-[#E7EBF0] bg-white px-3 py-2">
                  <span className="text-[#788596]">Lajur / Motif:</span>{' '}
                  <b className="text-[#263445]">
                    {(profile.textile_bands || []).length} lajur • {(profile.motifs || []).length} motif
                  </b>
                </div>
                <div className="rounded-lg border border-[#E7EBF0] bg-white px-3 py-2 truncate" title={profile.image_hash}>
                  <span className="text-[#788596]">SHA-256:</span>{' '}
                  <span className="font-mono text-[#263445]">{profile.image_hash?.slice(0, 14)}…</span>
                </div>
              </div>

              {profile.status_reason && (
                <div className="text-[11px] text-[#546476] bg-[#FAFBFD] border border-[#E7EBF0] rounded-lg px-3 py-2">
                  <b className="text-[#263445]">Catatan Status:</b> {profile.status_reason}
                </div>
              )}
            </div>
          </section>

          {/* Structural Features Section */}
          <section className="space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-[#263445]">Fitur Struktural (S1–S5)</h2>
              <StatusBadge status={profile.recoverability_status} />
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
              {(['S1', 'S2', 'S2h', 'S2v', 'S3', 'S4', 'S5'] as const).map((code) => {
                const sf = profile.structural_features[code];
                if (!sf) return null;
                return (
                  <div key={code} className="card p-4 space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-bold text-[#233B59]">{sf.code}</span>
                      <StatusBadge status={sf.recoverability_status} />
                    </div>
                    <div className="text-xs text-[#788596]">{sf.name}</div>
                    <div className="text-2xl font-semibold text-[#263445]">{Number(sf.value).toFixed(4)}</div>
                    <div className="text-[11px] font-mono bg-[#F7F8FA] p-2 rounded border border-[#E7EBF0] text-[#546476]">
                      {sf.formula}
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Row Activity Chart */}
            <div className="card p-5">
              <h3 className="text-sm font-semibold text-[#263445] mb-3">Profil Aktivitas Baris (S5)</h3>
              <div className="h-48">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={rowChartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E7EBF0" />
                    <XAxis dataKey="row" tick={{ fontSize: 11, fill: '#788596' }} />
                    <YAxis domain={[0, 1]} tick={{ fontSize: 11, fill: '#788596' }} />
                    <Tooltip />
                    <Area type="monotone" dataKey="density" stroke="#233B59" fill="#7198BB" fillOpacity={0.25} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>
          </section>

          {/* Color Features Section */}
          <section className="space-y-3">
            <h2 className="text-base font-semibold text-[#263445]">Fitur Warna (C1–C4, CIELAB &amp; CIEDE2000)</h2>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
              {(['C1', 'C2', 'C3', 'C4'] as const).map((code) => {
                const cf = profile.color_features[code];
                if (!cf) return null;
                return (
                  <div key={code} className="card p-4 space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-bold text-[#39877F]">{cf.code}</span>
                      <StatusBadge status={cf.recoverability_status} />
                    </div>
                    <div className="text-xs text-[#788596]">{cf.name}</div>
                    <div className="text-sm font-semibold text-[#263445] break-all">
                      {typeof cf.value === 'object' ? JSON.stringify(cf.value) : String(cf.value)}
                    </div>
                    <div className="text-[11px] font-mono bg-[#F7F8FA] p-2 rounded border border-[#E7EBF0] text-[#546476]">
                      {cf.formula}
                    </div>
                  </div>
                );
              })}
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <div className="card p-5">
                <h3 className="text-sm font-semibold text-[#263445] mb-3">Distribusi Luas Warna (C1)</h3>
                <div className="h-52">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={colorChartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E7EBF0" />
                      <XAxis dataKey="label" tick={{ fontSize: 9, fill: '#788596' }} interval={0} />
                      <YAxis unit="%" tick={{ fontSize: 11, fill: '#788596' }} />
                      <Tooltip formatter={(v: any) => [`${v}%`, 'Porsi']} />
                      <Bar dataKey="pct" radius={[4, 4, 0, 0]}>
                        {colorChartData.map((entry: any, idx: number) => (
                          <Cell key={idx} fill={entry.hex} stroke="#E7EBF0" />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="card p-5 overflow-x-auto">
                <h3 className="text-sm font-semibold text-[#263445] mb-1">Komposisi Warna pada Gambar &amp; Padanan Benang ModulLidi (C001–C035)</h3>
                <p className="text-[11px] text-[#788596] mb-3">
                  Nama warna dihitung dinamis dari koordinat CIELAB (ΔE00). Padanan kode benang berbasis jarak CIEDE2000 terdekat, tetap perlu dicocokkan dengan benang fisik.
                </p>
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-[#E7EBF0] text-[#788596]">
                    <tr>
                      <th className="py-1.5 pr-3">Warna pada Gambar</th>
                      <th className="py-1.5 pr-3">Peran Warna</th>
                      <th className="py-1.5 pr-3">Porsi Bidang Kain</th>
                      <th className="py-1.5 pr-3">Beda Warna (ΔE00)</th>
                      <th className="py-1.5">3 Padanan Benang ModulLidi</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E7EBF0]">
                    {profile.palette.map((c: any) => {
                      const roleLabel =
                        c.role === 'dominant' ? 'Warna Utama' : c.role === 'accent' ? 'Warna Aksen' : 'Warna Tambahan';
                      return (
                        <tr key={c.color_index}>
                          <td className="py-2 pr-3">
                            <div className="flex items-center gap-2">
                              <span className="w-4 h-4 rounded border border-[#D4DCE6] shrink-0" style={{ backgroundColor: c.hex }} />
                              <div className="leading-tight">
                                <div className="font-semibold text-[#263445]">{c.color_name || c.name || '-'}</div>
                                <div className="font-mono text-[10px] text-[#788596]">{c.hex}</div>
                              </div>
                            </div>
                          </td>
                          <td className="py-2 pr-3 text-[#263445]">{roleLabel}</td>
                          <td className="py-2 pr-3 font-medium">{(c.area_ratio * 100).toFixed(2)}%</td>
                          <td className="py-2 pr-3 font-mono">{c.delta_e00_to_dominant.toFixed(2)}</td>
                          <td className="py-2 text-[11px] text-[#546476]">
                            <div className="flex flex-wrap gap-1.5">
                              {(c.digital_candidates || []).map((k: any) => (
                                <span
                                  key={k.code}
                                  title={`${k.code} — ${k.color_name || ''} (${k.hex}) • ΔE00 = ${k.delta_e00.toFixed(2)}`}
                                  className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-[#F7F8FA] border border-[#E7EBF0]"
                                >
                                  <span
                                    className="w-2.5 h-2.5 rounded-sm border border-[#D4DCE6] shrink-0"
                                    style={{ backgroundColor: k.hex }}
                                  />
                                  <span className="font-mono font-semibold text-[#39877F]">{k.code}</span>
                                  {k.color_name && <span className="text-[#263445] font-medium">{k.color_name}</span>}
                                  <span className="font-mono text-[10px] text-[#788596]">{k.hex}</span>
                                  <span className="font-mono text-[10px] text-[#788596]">(ΔE {k.delta_e00.toFixed(1)})</span>
                                </span>
                              ))}
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          </section>

          {/* Provenance Card */}
          <div className="card p-5 text-xs space-y-2">
            <h3 className="text-sm font-semibold text-[#263445]">Asal-Usul Data (PROV-O) &amp; Konsistensi</h3>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-[#546476]">
              <div>ID Aktivitas: <span className="font-mono text-[#263445]">{profile.provenance.activity_id}</span></div>
              <div>Agen Ekstraksi: <span className="font-mono text-[#263445]">{profile.provenance.agent_id}</span></div>
              <div>Konfigurasi: <span className="font-mono text-[#263445]">v{profile.configuration_version} ({profile.provenance.config_hash})</span></div>
            </div>
            <div className="text-[#788596]">{profile.status_reason}</div>
          </div>
        </>
      )}
    </div>
  );
}
