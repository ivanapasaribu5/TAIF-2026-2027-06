import React, { useEffect, useMemo, useRef, useState } from 'react';
import { ChevronDown, Search, X } from 'lucide-react';

export interface SearchableOption {
  value: string;
  label: string;
  sublabel?: string;
}

interface SearchableSelectProps {
  options: SearchableOption[];
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  className?: string;
}

export function SearchableSelect({
  options,
  value,
  onChange,
  placeholder = 'Cari & pilih desain...',
  className = 'w-80',
}: SearchableSelectProps) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const containerRef = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);

  const selected = useMemo(() => options.find((o) => o.value === value) || null, [options, value]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return options.slice(0, 80);
    return options
      .filter(
        (o) =>
          o.label.toLowerCase().includes(q) ||
          (o.sublabel && o.sublabel.toLowerCase().includes(q)) ||
          o.value.toLowerCase().includes(q)
      )
      .slice(0, 80);
  }, [options, query]);

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', onDocClick);
    return () => document.removeEventListener('mousedown', onDocClick);
  }, []);

  useEffect(() => {
    if (open) {
      setTimeout(() => inputRef.current?.focus(), 0);
    } else {
      setQuery('');
    }
  }, [open]);

  return (
    <div ref={containerRef} className={`relative ${className}`}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="w-full h-10 px-3 rounded-lg border border-[#E7EBF0] bg-white text-left text-xs text-[#263445] flex items-center justify-between gap-2 hover:border-[#C7D3DF] focus:outline-none focus:ring-2 focus:ring-[#7198BB]/40 focus:border-[#233B59]"
      >
        <span className="truncate font-medium">
          {selected ? selected.label : <span className="text-[#788596] font-normal">{placeholder}</span>}
        </span>
        <ChevronDown className="w-4 h-4 text-[#788596] shrink-0" />
      </button>

      {open && (
        <div className="absolute right-0 mt-1.5 w-full min-w-[280px] z-40 bg-white border border-[#E7EBF0] rounded-xl shadow-lg overflow-hidden">
          <div className="p-2 border-b border-[#E7EBF0] bg-[#FAFBFD] flex items-center gap-2">
            <Search className="w-3.5 h-3.5 text-[#788596] shrink-0" />
            <input
              ref={inputRef}
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={placeholder}
              className="w-full bg-transparent text-xs text-[#263445] placeholder-[#788596] focus:outline-none"
            />
            {query && (
              <button
                type="button"
                onClick={() => setQuery('')}
                className="text-[#788596] hover:text-[#263445]"
                aria-label="Bersihkan pencarian"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>
          <div className="max-h-64 overflow-y-auto divide-y divide-[#F1F4F8]">
            {filtered.length === 0 ? (
              <div className="px-3 py-4 text-center text-xs text-[#788596]">Tidak ada hasil cocok.</div>
            ) : (
              filtered.map((opt) => {
                const active = opt.value === value;
                return (
                  <button
                    key={opt.value}
                    type="button"
                    onClick={() => {
                      onChange(opt.value);
                      setOpen(false);
                    }}
                    className={`w-full px-3 py-2 text-left text-xs transition-colors ${
                      active ? 'bg-[#EEF4FA] text-[#233B59] font-semibold' : 'text-[#263445] hover:bg-[#F7F8FA]'
                    }`}
                  >
                    <div className="truncate">{opt.label}</div>
                    {opt.sublabel && <div className="text-[10px] text-[#788596] truncate">{opt.sublabel}</div>}
                  </button>
                );
              })
            )}
          </div>
          <div className="px-3 py-1.5 bg-[#FAFBFD] border-t border-[#E7EBF0] text-[10px] text-[#788596]">
            Menampilkan {filtered.length} dari {options.length} item
          </div>
        </div>
      )}
    </div>
  );
}
