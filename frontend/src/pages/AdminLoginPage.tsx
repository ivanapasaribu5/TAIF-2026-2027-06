import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useMutation } from '@tanstack/react-query';
import { ArrowLeft, ArrowRight, Eye, EyeOff, Lock, ShieldCheck } from 'lucide-react';
import { api, authStorage } from '../services/api';
import { ErrorBanner } from '../components/UI';

export function AdminLoginPage() {
  const navigate = useNavigate();
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);

  const loginMutation = useMutation({
    mutationFn: () => api.authLogin(password),
    onSuccess: (res) => {
      authStorage.setToken(res.token);
      navigate('/admin', { replace: true });
    },
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!password.trim()) return;
    loginMutation.mutate();
  };

  return (
    <div className="min-h-screen w-full grid grid-cols-1 lg:grid-cols-12 bg-[#F7F8FA]">
      {/* Left Architectural Editorial Panel */}
      <div className="hidden lg:flex lg:col-span-6 bg-[#233B59] text-white relative overflow-hidden flex-col justify-between p-12">
        {/* Subtle Animated Weaving Grid SVG Background */}
        <svg
          className="absolute inset-0 w-full h-full opacity-20 pointer-events-none"
          xmlns="http://www.w3.org/2000/svg"
        >
          <defs>
            <pattern id="ulos-grid" width="40" height="40" patternUnits="userSpaceOnUse">
              <path d="M 40 0 L 0 0 0 40" fill="none" stroke="#7198BB" strokeWidth="0.7" />
            </pattern>
          </defs>
          <rect width="100%" height="100%" fill="url(#ulos-grid)" />
          <g className="animate-weave-pulse">
            <rect x="80" y="120" width="40" height="40" fill="#39877F" />
            <rect x="120" y="160" width="40" height="40" fill="#7198BB" />
            <rect x="160" y="120" width="40" height="40" fill="#39877F" />
            <rect x="320" y="280" width="40" height="40" fill="#39877F" />
            <rect x="360" y="320" width="40" height="40" fill="#7198BB" />
            <rect x="400" y="280" width="40" height="40" fill="#39877F" />
          </g>
        </svg>

        {/* Top Brand */}
        <div className="relative z-10 flex items-center gap-3 animate-fade-slide-up">
          <img src="/favicon.svg" alt="UlosGraph" className="w-10 h-10 rounded-lg border border-white/20" />
          <div>
            <div className="text-sm font-semibold tracking-tight">UlosGraph Admin</div>
            <div className="text-xs text-[#B7C7D8]">Institut Teknologi Del • DiTenun</div>
          </div>
        </div>

        {/* Center Editorial Copy */}
        <div className="relative z-10 max-w-lg space-y-6 animate-fade-slide-up-delay">
          <div className="inline-flex items-center gap-2 text-xs font-medium text-[#A9D5CE] border border-[#39877F]/50 bg-[#39877F]/15 px-3 py-1 rounded-full">
            <ShieldCheck className="w-3.5 h-3.5" />
            Panel Administrasi & Riset Terproteksi
          </div>
          <h2 className="text-3xl font-semibold leading-snug tracking-tight">
            Ekstraksi Fitur Visual &amp; Graf Pengetahuan Budaya Ulos
          </h2>
          <p className="text-sm text-[#C9D6E4] leading-relaxed">
            Kelola sinkronisasi otomatis ModulLidi &amp; Ulospedia, inspeksi grid 10×10, analisis fitur S1–S5 &amp; C1–C4,
            validasi SHACL pada Graf Pengetahuan 3 lapisan, pembuatan draf lembar pola PDF, hingga evaluasi E1–E6.
          </p>

          <div className="grid grid-cols-3 gap-3 pt-2 animate-subtle-drift">
            {[
              { label: 'Pengolahan Citra', value: 'S1–S5 & C1–C4' },
              { label: 'Graf Pengetahuan', value: '3 Lapisan + SHACL' },
              { label: 'Evaluasi Riset', value: 'E1–E6 + Bootstrap' },
            ].map((item) => (
              <div key={item.label} className="rounded-xl bg-white/5 border border-white/10 p-3.5">
                <div className="text-[11px] text-[#9FB4C9]">{item.label}</div>
                <div className="text-xs font-semibold text-white mt-1">{item.value}</div>
              </div>
            ))}
          </div>
        </div>

        {/* Bottom Note */}
        <div className="relative z-10 text-xs text-[#9FB4C9]">
          Perangkat Lunak Riset Reprodusibel • DuckDB + Oxigraph PROV-O
        </div>
      </div>

      {/* Right Login Form Panel */}
      <div className="lg:col-span-6 flex flex-col justify-between p-6 sm:p-10 lg:p-16">
        <div className="flex items-center justify-between">
          <Link
            to="/"
            className="inline-flex items-center gap-1.5 text-xs font-medium text-[#788596] hover:text-[#233B59] transition-colors"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            Kembali ke Halaman Publik
          </Link>
          <span className="text-xs text-[#788596]">Portal Admin UlosGraph</span>
        </div>

        <div className="w-full max-w-md mx-auto my-auto py-10 animate-fade-slide-up">
          <div className="space-y-2 mb-6">
            <div className="w-10 h-10 rounded-xl bg-[#EEF4FA] border border-[#D3E1EE] text-[#233B59] flex items-center justify-center">
              <Lock className="w-4 h-4" />
            </div>
            <h1 className="text-2xl font-semibold text-[#263445] tracking-tight">Masuk ke Panel Admin</h1>
            <p className="text-sm text-[#788596]">
              Otentikasi diperlukan untuk menjalankan ekstraksi, mengubah klaim budaya, dan mengelola konfigurasi.
            </p>
          </div>

          <form onSubmit={handleSubmit} className="card p-6 sm:p-7 space-y-5">
            <div className="space-y-1.5">
              <label htmlFor="admin-password" className="block text-xs font-semibold text-[#263445]">
                Password Admin
              </label>
              <div className="search-box h-11">
                <Lock className="w-4 h-4 text-[#788596] shrink-0" />
                <input
                  id="admin-password"
                  type={showPassword ? 'text' : 'password'}
                  placeholder="Masukkan password admin..."
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  autoFocus
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  className="text-[#788596] hover:text-[#263445] transition-colors shrink-0"
                  aria-label={showPassword ? 'Sembunyikan password' : 'Tampilkan password'}
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            {loginMutation.isError && <ErrorBanner message={(loginMutation.error as Error).message} />}

            <button
              type="submit"
              className="btn-primary w-full h-11 text-sm group"
              disabled={!password.trim() || loginMutation.isPending}
            >
              <span>{loginMutation.isPending ? 'Memverifikasi Kredensial...' : 'Masuk ke Dashboard Admin'}</span>
              {!loginMutation.isPending && (
                <ArrowRight className="w-4 h-4 transition-transform group-hover:translate-x-0.5" />
              )}
            </button>
          </form>
        </div>

        <div className="text-center text-xs text-[#788596]">
          Konfigurasi kredensial dibaca secara aman dari file lingkungan lokal.
        </div>
      </div>
    </div>
  );
}
