import React from 'react';
import { AlertCircle, Inbox } from 'lucide-react';

export function StatusBadge({ status }: { status?: string | null }) {
  const s = (status || 'Not Evaluated').toLowerCase();
  let cls = 'bg-[#F1F4F8] text-[#4E5D6C] border-[#E7EBF0]';
  if (['exact', 'terkonfirmasi', 'completed', 'lengkap', 'terverifikasi', 'pass', 'valid', 'healthy'].includes(s)) {
    cls = 'bg-[#EDF7F3] text-[#39866D] border-[#C6E6DA]';
  } else if (['approximate', 'bersumber', 'running', 'belum_lengkap', 'belum_diperiksa'].includes(s)) {
    cls = 'bg-[#FDF6EC] text-[#C18B43] border-[#F0D9B5]';
  } else if (['not_recoverable', 'failed', 'invalid', 'ditolak', 'fail'].includes(s)) {
    cls = 'bg-[#FDEFEF] text-[#C45E5E] border-[#F2CACA]';
  } else if (['tercatat'].includes(s)) {
    cls = 'bg-[#EEF4FA] text-[#233B59] border-[#D3E1EE]';
  }
  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium border ${cls}`}>
      {status || 'Not Evaluated'}
    </span>
  );
}

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description: string;
  actions?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 mb-6">
      <div>
        <h1 className="text-xl font-semibold text-[#263445] tracking-tight">{title}</h1>
        <p className="text-sm text-[#788596] mt-0.5">{description}</p>
      </div>
      {actions && <div className="flex items-center gap-2 flex-wrap">{actions}</div>}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="card p-10 text-center flex flex-col items-center justify-center">
      <div className="w-11 h-11 rounded-full bg-[#F7F8FA] border border-[#E7EBF0] flex items-center justify-center mb-3">
        <Inbox className="w-5 h-5 text-[#788596]" />
      </div>
      <h3 className="text-sm font-semibold text-[#263445]">{title}</h3>
      <p className="text-xs text-[#788596] max-w-md mt-1">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorBanner({ message }: { message: string }) {
  return (
    <div className="rounded-xl border border-[#F2CACA] bg-[#FDEFEF] p-4 flex items-start gap-3 text-sm text-[#C45E5E]">
      <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" />
      <div>
        <p className="font-medium">Terjadi kesalahan</p>
        <p className="text-xs mt-0.5 opacity-90">{message}</p>
      </div>
    </div>
  );
}

export function LoadingSpinner({ label = 'Memuat data dari backend...' }: { label?: string }) {
  return (
    <div className="card p-10 flex items-center justify-center gap-3 text-sm text-[#788596]">
      <div className="w-4 h-4 border-2 border-[#E7EBF0] border-t-[#233B59] rounded-full animate-spin" />
      <span>{label}</span>
    </div>
  );
}
