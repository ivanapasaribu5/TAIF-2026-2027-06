import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { ArrowBigUp, CheckCircle2 } from 'lucide-react';
import { api } from '../services/api';
import { ErrorBanner } from '../components/UI';

const ULOS_TYPES = ['Harungguan', 'Sadum', 'Puca', 'Lainnya'];
const BRAND = '#0B30A0';

export function ExtractionPage() {
  const qc = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [ulosType, setUlosType] = useState('');

  const extractMutation = useMutation({
    mutationFn: async () => {
      if (!file) throw new Error('Pilih file gambar terlebih dahulu.');
      if (!ulosType) throw new Error('Pilih jenis ulos terlebih dahulu.');
      const fd = new FormData();
      fd.append('file', file);
      fd.append('ulos_type', ulosType);
      return api.extractUpload(fd);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['runs'] });
      qc.invalidateQueries({ queryKey: ['designs'] });
      qc.invalidateQueries({ queryKey: ['dashboard-summary'] });
      qc.invalidateQueries({ queryKey: ['health'] });
    },
  });

  const pickFile = (list: FileList | null) => {
    const f = list?.[0];
    if (f) setFile(f);
  };

  const result = extractMutation.data;

  return (
    <div className="relative mx-auto max-w-5xl py-10">
      {/* slanted blue backdrop */}
      <div
        className="absolute inset-0 rounded-2xl"
        style={{ background: BRAND, clipPath: 'polygon(0 0, 100% 0, 100% 52%, 0 100%)' }}
      />

      <div className="relative px-6 pt-12 pb-10 text-center text-white">
        <h1 className="text-2xl md:text-3xl font-bold">Ekstraksi Fitur &amp; Knowledge Graph</h1>
        <p className="mt-3 mx-auto max-w-3xl text-sm font-medium leading-relaxed">
          Unggah gambar desain ulos hasil Modul Lidi atau Pewarnaan. Sistem mengekstraksi motif, fitur warna C1–C4,
          fitur struktural S1–S5, dan informasi lidi, lalu menautkannya dengan pengetahuan budaya dalam knowledge graph.
        </p>
      </div>

      <div className="relative mx-6 md:mx-16 rounded-xl bg-white shadow-lg px-6 py-12">
        <div className="mx-auto max-w-sm space-y-6">
          <div className="space-y-2">
            <span className="block text-sm text-[#111827]">Gambar Desain</span>
            <div
              role="button"
              tabIndex={0}
              className="border border-dashed p-8 text-center cursor-pointer bg-[#F8FAFF] transition-colors hover:bg-[#EEF2FF]"
              style={{ borderColor: BRAND }}
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault();
                pickFile(e.dataTransfer.files);
              }}
              onClick={() => document.getElementById('ta06-file-input')?.click()}
              onKeyDown={(e) => e.key === 'Enter' && document.getElementById('ta06-file-input')?.click()}
            >
              <ArrowBigUp className="w-6 h-6 mx-auto mb-2" style={{ color: BRAND, fill: BRAND }} />
              <p className="text-sm font-semibold" style={{ color: BRAND }}>
                {file ? file.name : 'Klik atau seret gambar ke sini'}
              </p>
              <p className="text-xs text-[#6B7280] mt-1">
                {file ? `${(file.size / 1024).toFixed(1)} KB` : 'PNG / JPG'}
              </p>
              <input
                id="ta06-file-input"
                type="file"
                accept="image/png,image/jpeg"
                className="hidden"
                onChange={(e) => pickFile(e.target.files)}
              />
            </div>
            <p className="text-[11px] leading-snug text-[#6B7280]">
              Gunakan PNG RGBA hasil unduhan Modul Lidi/Pewarnaan. Berkas JPG tetap diproses, tetapi status hasil paling
              tinggi approximate.
            </p>
          </div>

          <div className="space-y-2">
            <label htmlFor="ta06-ulos-type" className="block text-sm text-[#111827]">
              Jenis Ulos
            </label>
            <select
              id="ta06-ulos-type"
              className={`w-full border border-[#D1D5DB] bg-white px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-[#0B30A0]/30 ${
                ulosType ? 'text-[#111827]' : 'text-[#9CA3AF]'
              }`}
              value={ulosType}
              onChange={(e) => setUlosType(e.target.value)}
            >
              <option value="" disabled>
                Pilih jenis ulos (contoh: Sadum)
              </option>
              {ULOS_TYPES.map((t) => (
                <option key={t} value={t} className="text-[#111827]">
                  {t}
                </option>
              ))}
            </select>
            <p className="text-[11px] leading-snug text-[#6B7280]">
              Dipakai untuk menautkan desain dengan klaim budaya pada korpus. Lihat daftar di Korpus Budaya.
            </p>
          </div>

          <button
            className="w-full py-3 text-sm font-medium text-white transition-opacity disabled:opacity-50 disabled:cursor-not-allowed"
            style={{ background: BRAND }}
            disabled={!file || !ulosType || extractMutation.isPending}
            onClick={() => extractMutation.mutate()}
          >
            {extractMutation.isPending ? 'Memproses...' : 'Ekstraksi Fitur'}
          </button>

          {extractMutation.isError && <ErrorBanner message={(extractMutation.error as Error).message} />}

          {extractMutation.isSuccess && result && (
            <div className="rounded-lg border border-[#C6E6DA] bg-[#EDF7F3] p-4 text-xs text-[#263445] space-y-1.5">
              <div className="flex items-center gap-2 font-semibold text-[#39866D]">
                <CheckCircle2 className="w-4 h-4" />
                Ekstraksi selesai
              </div>
              <div>
                Status: <b>{result.profile.recoverability_status}</b> • SHACL:{' '}
                <b>{result.shacl.conforms ? 'Valid' : 'Ditolak'}</b>
              </div>
              <div className="flex gap-3 pt-1">
                <Link
                  to={`/admin/inspector?profile=${encodeURIComponent(result.profile.profile_id)}`}
                  className="font-semibold underline"
                  style={{ color: BRAND }}
                >
                  Lihat hasil →
                </Link>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
