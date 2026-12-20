import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Check, ChevronDown, Search } from 'lucide-react';

export interface ComboboxOption {
  value: string;
  label: string;
  sublabel?: string;
  badge?: string;
}

interface SearchableComboboxProps {
  id: string;
  label: string;
  value: string;
  options: ComboboxOption[];
  onChange: (val: string) => void;
  disabled?: boolean;
  placeholder?: string;
  compact?: boolean;
}

export const SearchableCombobox: React.FC<SearchableComboboxProps> = ({
  id,
  label,
  value,
  options,
  onChange,
  disabled = false,
  placeholder = 'Search...',
  compact = false,
}) => {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [activeIdx, setActiveIdx] = useState(0);
  const containerRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const selected = useMemo(
    () => options.find((o) => o.value === value) ?? { value, label: value.replace(/_/g, ' ') },
    [options, value]
  );

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return options;
    return options.filter(
      (o) =>
        o.label.toLowerCase().includes(q) ||
        o.value.toLowerCase().includes(q) ||
        (o.sublabel && o.sublabel.toLowerCase().includes(q))
    );
  }, [options, query]);

  useEffect(() => {
    setActiveIdx(0);
  }, [query, open]);

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
        setQuery('');
      }
    };
    document.addEventListener('mousedown', onDocClick);
    return () => document.removeEventListener('mousedown', onDocClick);
  }, []);

  const handleOpen = () => {
    if (disabled) return;
    setOpen((o) => !o);
    setTimeout(() => inputRef.current?.focus(), 10);
  };

  const commit = (val: string) => {
    onChange(val);
    setOpen(false);
    setQuery('');
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') {
      setOpen(false);
      setQuery('');
    } else if (e.key === 'ArrowDown') {
      e.preventDefault();
      setActiveIdx((i) => Math.min(filtered.length - 1, i + 1));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setActiveIdx((i) => Math.max(0, i - 1));
    } else if (e.key === 'Enter' && filtered[activeIdx]) {
      e.preventDefault();
      commit(filtered[activeIdx].value);
    }
  };

  return (
    <div ref={containerRef} className="relative w-full">
      <button
        id={id}
        type="button"
        role="combobox"
        aria-label={label}
        aria-expanded={open}
        aria-controls={`${id}-listbox`}
        disabled={disabled}
        onClick={handleOpen}
        className={`flex w-full items-center justify-between gap-2 rounded border text-left transition-colors focus:outline-none focus:ring-1 focus:ring-studio-accent ${
          compact ? 'px-2 py-1 text-xs' : 'px-2.5 py-1.5 text-xs'
        } ${
          disabled
            ? 'cursor-not-allowed border-studio-border/50 bg-studio-bg/60 text-studio-muted'
            : 'border-studio-border bg-studio-bg text-studio-ink hover:border-studio-accent/60'
        }`}
      >
        <span className="truncate font-medium capitalize">{selected.label || placeholder}</span>
        <ChevronDown className={`h-3.5 w-3.5 shrink-0 text-studio-muted transition-transform ${open ? 'rotate-180' : ''}`} />
      </button>

      {open && (
        <div
          id={`${id}-listbox`}
          role="listbox"
          aria-label={label}
          className="absolute left-0 right-0 z-50 mt-1 overflow-hidden rounded-md border border-studio-border bg-studio-elevated shadow-2xl"
        >
          <div className="flex items-center gap-1.5 border-b border-studio-border px-2 py-1.5">
            <Search className="h-3.5 w-3.5 text-studio-muted" />
            <input
              ref={inputRef}
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder={placeholder}
              className="w-full bg-transparent text-xs text-studio-ink placeholder-studio-muted focus:outline-none"
            />
          </div>
          <div className="max-h-56 overflow-y-auto py-1">
            {filtered.length === 0 ? (
              <div className="px-2.5 py-2 text-xs text-studio-muted">No matching options</div>
            ) : (
              filtered.map((opt, idx) => {
                const isSelected = opt.value === value;
                const isActive = idx === activeIdx;
                return (
                  <button
                    key={opt.value}
                    type="button"
                    role="option"
                    aria-selected={isSelected}
                    onMouseEnter={() => setActiveIdx(idx)}
                    onClick={() => commit(opt.value)}
                    className={`flex w-full items-center justify-between gap-2 px-2.5 py-1.5 text-left text-xs transition-colors ${
                      isActive ? 'bg-studio-accent/20 text-studio-ink' : 'text-studio-ink/90 hover:bg-white/5'
                    }`}
                  >
                    <div className="min-w-0 flex-1">
                      <div className="truncate font-medium capitalize">{opt.label}</div>
                      {opt.sublabel && <div className="truncate text-[10px] text-studio-muted">{opt.sublabel}</div>}
                    </div>
                    <div className="flex items-center gap-1.5">
                      {opt.badge && (
                        <span className="rounded bg-studio-bg px-1.5 py-0.5 text-[9px] uppercase tracking-wider text-studio-muted">
                          {opt.badge}
                        </span>
                      )}
                      {isSelected && <Check className="h-3.5 w-3.5 text-studio-accent" />}
                    </div>
                  </button>
                );
              })
            )}
          </div>
        </div>
      )}
    </div>
  );
};
