import React, { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { BookPlus, DownloadCloud, History, Search } from 'lucide-react';
import { api } from '../services/api';
import { EmptyState, ErrorBanner, LoadingSpinner, PageHeader, StatusBadge } from '../components/UI';

export function ClaimsPage() {
  const qc = useQueryClient();
  const [statusFilter, setStatusFilter] = useState('all');
  const [ulosFilter, setUlosFilter] = useState('all');
  const [searchQuery, setSearchQuery] = useState('');
  const [showAdd, setShowAdd] = useState(false);
  const [transitionId, setTransitionId] = useState<string | null>(null);
  const [trForm, setTrForm] = useState({ new_status: 'Bersumber', reviewer: '', evidence_note: '' });
  const [form, setForm] = useState({
    ulos_type: 'Harungguan',
    category: 'makna',
    statement: '',
    source_title: '',
    source_type: 'literatur_akademik',
    source_locator: '',
    page_or_line: '',
    quote: '',
    context: '',
    relation_type: 'mendukung',
    reviewer: '',
  });

  const { data, isLoading, error } = useQuery({
    queryKey: ['claims', ulosFilter, statusFilter],
    queryFn: () => api.listClaims(ulosFilter, statusFilter),
  });

  const importRepo = useMutation({
    mutationFn: api.importUlospediaRepo,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['claims'] });
      qc.invalidateQueries({ queryKey: ['dashboard-summary'] });
      qc.invalidateQueries({ queryKey: ['health'] });
    },
  });

  const addClaim = useMutation({
    mutationFn: () => api.createClaim(form),
    onSuccess: () => {
      setShowAdd(false);
      setForm({ ...form, statement: '', quote: '', source_title: '', source_locator: '', page_or_line: '' });
      qc.invalidateQueries({ queryKey: ['claims'] });
      qc.invalidateQueries({ queryKey: ['dashboard-summary'] });
    },
  });

  const transition = useMutation({
    mutationFn: () => api.transitionClaim(transitionId!, trForm),
    onSuccess: () => {
      setTransitionId(null);
      setTrForm({ new_status: 'Bersumber', reviewer: '', evidence_note: '' });
      qc.invalidateQueries({ queryKey: ['claims'] });
      qc.invalidateQueries({ queryKey: ['dashboard-summary'] });
    },
  });

  const rawItems: any[] = data?.items || [];
  const items = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return rawItems;
    return rawItems.filter(
      (c) =>
        String(c.statement || '').toLowerCase().includes(q) ||
        String(c.ulos_type || '').toLowerCase().includes(q) ||
        String(c.category || '').toLowerCase().includes(q) ||
        String(c.source_title || '').toLowerCase().includes(q) ||
        String(c.quote || '').toLowerCase().includes(q)
    );
  }, [rawItems, searchQuery]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Korpus Klaim Budaya"
        description="Korpus klaim budaya berbasis sumber dan audit pemeriksaan (Tercatat → Bersumber → Terkonfirmasi). Tanpa verifikasi otomatis."
        actions={
          <>
            <button className="btn-teal" onClick={() => importRepo.mutate()} disabled={importRepo.isPending}>
              <DownloadCloud className="w-4 h-4" />
              {importRepo.isPending ? 'Mengimpor...' : 'Impor dari Repositori Ulospedia'}
            </button>
            <button className="btn-primary" onClick={() => setShowAdd(!showAdd)}>
              <BookPlus className="w-4 h-4" /> Tambah Klaim Bersumber
            </button>
          </>
        }
      />

      {importRepo.isSuccess && (
        <div className="rounded-xl border border-[#C6E6DA] bg-[#EDF7F3] px-4 py-3 text-xs text-[#39866D]">
          Diimpor {importRepo.data.imported_count} klaim baru dari repositori Ulospedia (status awal: Tercatat; SHACL synced: {importRepo.data.kg_synced}).
        </div>
      )}

      {showAdd && (
        <div className="card p-5 space-y-3">
          <h3 className="text-sm font-semibold text-[#263445]">Catat Klaim Budaya Baru (Wajib Bersumber)</h3>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <select className="input-base" value={form.ulos_type} onChange={(e) => setForm({ ...form, ulos_type: e.target.value })}>
              <option value="Harungguan">Harungguan</option>
              <option value="Sadum">Sadum</option>
              <option value="Puca">Puca</option>
              <option value="Umum (Ulos Batak)">Umum (Ulos Batak)</option>
            </select>
            <input className="input-base" placeholder="Kategori (makna/fungsi/sejarah/teknik)" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} />
            <select className="input-base" value={form.relation_type} onChange={(e) => setForm({ ...form, relation_type: e.target.value })}>
              <option value="mendukung">Mendukung</option>
              <option value="bertentangan">Bertentangan</option>
            </select>
          </div>
          <textarea className="input-base" rows={2} placeholder="Pernyataan klaim budaya..." value={form.statement} onChange={(e) => setForm({ ...form, statement: e.target.value })} />
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <input className="input-base" placeholder="Judul Sumber Dokumen" value={form.source_title} onChange={(e) => setForm({ ...form, source_title: e.target.value })} />
            <input className="input-base" placeholder="Locator / URL / ISBN / Path" value={form.source_locator} onChange={(e) => setForm({ ...form, source_locator: e.target.value })} />
            <input className="input-base" placeholder="Halaman / Baris (cth: hlm. 42)" value={form.page_or_line} onChange={(e) => setForm({ ...form, page_or_line: e.target.value })} />
          </div>
          <input className="input-base" placeholder="Kutipan langsung dari sumber" value={form.quote} onChange={(e) => setForm({ ...form, quote: e.target.value })} />
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <input className="input-base" placeholder="Konteks klaim" value={form.context} onChange={(e) => setForm({ ...form, context: e.target.value })} />
            <input className="input-base" placeholder="Identitas pencatat / peneliti" value={form.reviewer} onChange={(e) => setForm({ ...form, reviewer: e.target.value })} />
          </div>
          {addClaim.isError && <ErrorBanner message={(addClaim.error as Error).message} />}
          <div className="flex justify-end gap-2">
            <button className="btn-outline" onClick={() => setShowAdd(false)}>Batal</button>
            <button className="btn-primary" onClick={() => addClaim.mutate()} disabled={addClaim.isPending}>
              Simpan Klaim (Status: Tercatat)
            </button>
          </div>
        </div>
      )}

      {/* Filter & Search bar */}
      <div className="card p-3.5 flex flex-wrap items-center justify-between gap-3 text-xs">
        <div className="flex flex-wrap items-center gap-2">
          {['all', 'Tercatat', 'Bersumber', 'Terkonfirmasi'].map((s) => (
            <button
              key={s}
              onClick={() => setStatusFilter(s)}
              className={`px-3 py-1.5 rounded-lg border font-medium transition-colors ${
                statusFilter === s
                  ? 'bg-[#233B59] text-white border-[#233B59]'
                  : 'bg-white text-[#263445] border-[#E7EBF0] hover:bg-[#F7F8FA]'
              }`}
            >
              {s === 'all' ? 'Semua Status' : s}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Filter jenis ulos"
            className="input-base h-9 py-1 px-2.5 text-xs w-44"
            value={ulosFilter}
            onChange={(e) => setUlosFilter(e.target.value)}
          >
            <option value="all">Semua Jenis Ulos</option>
            <option value="Harungguan">Harungguan</option>
            <option value="Sadum">Sadum</option>
            <option value="Puca">Puca</option>
            <option value="Umum (Ulos Batak)">Umum (Ulos Batak)</option>
          </select>

          <div className="search-box h-9 w-60 px-2.5">
            <Search className="w-3.5 h-3.5 text-[#788596] shrink-0" />
            <input
              type="text"
              className="text-xs"
              placeholder="Cari pernyataan, sumber, kategori..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
          </div>
        </div>
      </div>

      {isLoading ? (
        <LoadingSpinner />
      ) : error ? (
        <ErrorBanner message={(error as Error).message} />
      ) : items.length === 0 ? (
        <EmptyState
          title="Korpus Klaim Budaya Masih Kosong"
          description="Klik 'Impor dari Ulospedia Repo' untuk mengekstrak teks budaya aktual dari repositori Ulospedia dengan provenance file/baris, atau tambah klaim akademik secara manual."
        />
      ) : (
        <div className="space-y-3">
          {items.map((c) => (
            <div key={c.claim_id} className="card p-4 space-y-2.5 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="font-semibold text-sm text-[#263445]">{c.ulos_type}</span>
                  <span className="px-2 py-0.5 rounded bg-[#F7F8FA] border border-[#E7EBF0] text-[#788596]">{c.category}</span>
                  <StatusBadge status={c.status} />
                </div>
                <button
                  className="btn-outline py-1 text-xs"
                  onClick={() => setTransitionId(transitionId === c.claim_id ? null : c.claim_id)}
                >
                  Catat Hasil Pemeriksaan
                </button>
              </div>
              <p className="text-sm text-[#263445] leading-relaxed">{c.statement}</p>
              <div className="text-[11px] text-[#788596] flex flex-wrap gap-x-4 gap-y-1">
                <span><b>Sumber:</b> {c.source_title}</span>
                {c.page_or_line && <span><b>Lokasi:</b> {c.page_or_line}</span>}
                <span><b>Relasi:</b> {c.relation_type}</span>
              </div>

              {transitionId === c.claim_id && (
                <div className="mt-2 p-3 rounded-lg bg-[#F7F8FA] border border-[#E7EBF0] space-y-2">
                  <div className="font-semibold text-[#263445]">Pembaruan Status Berdasarkan Pemeriksaan Manual</div>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                    <select className="input-base text-xs" value={trForm.new_status} onChange={(e) => setTrForm({ ...trForm, new_status: e.target.value })}>
                      <option value="Tercatat">Tercatat</option>
                      <option value="Bersumber">Bersumber</option>
                      <option value="Terkonfirmasi">Terkonfirmasi</option>
                    </select>
                    <input className="input-base text-xs" placeholder="Identitas pemeriksa / pakar" value={trForm.reviewer} onChange={(e) => setTrForm({ ...trForm, reviewer: e.target.value })} />
                    <input className="input-base text-xs" placeholder="Catatan bukti pemeriksaan (wajib)" value={trForm.evidence_note} onChange={(e) => setTrForm({ ...trForm, evidence_note: e.target.value })} />
                  </div>
                  {transition.isError && <ErrorBanner message={(transition.error as Error).message} />}
                  <button
                    className="btn-primary py-1.5 text-xs"
                    disabled={!trForm.reviewer.trim() || !trForm.evidence_note.trim() || transition.isPending}
                    onClick={() => transition.mutate()}
                  >
                    Simpan Audit Pemeriksaan
                  </button>
                </div>
              )}

              {c.history?.length > 0 && (
                <div className="pt-2 border-t border-[#E7EBF0] space-y-1">
                  <div className="text-[11px] font-medium text-[#788596] flex items-center gap-1">
                    <History className="w-3 h-3" /> Riwayat Audit ({c.history.length})
                  </div>
                  {c.history.slice(0, 3).map((h: any) => (
                    <div key={h.history_id} className="text-[11px] text-[#788596]">
                      {h.previous_status || 'Baru'} → <b>{h.new_status}</b> oleh <b>{h.reviewer}</b> — "{h.evidence_note}" ({new Date(h.changed_at).toLocaleString('id-ID')})
                    </div>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
