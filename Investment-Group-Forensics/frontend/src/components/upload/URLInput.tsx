import { useRef, useState } from 'react';
import { Link2, Trash2, Radar } from 'lucide-react';
import { isValidUrl } from '@/utils/format';

interface URLInputProps {
  value: string;
  onChange: (v: string) => void;
  onAnalyse: () => void;
  busy?: boolean;
}

export default function URLInput({ value, onChange, onAnalyse, busy = false }: URLInputProps) {
  const [touched, setTouched] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const invalid = touched && value.length > 0 && !isValidUrl(value);

  return (
    <div>
      <label htmlFor="url-input" className="mb-2 block text-xs font-medium uppercase tracking-wider text-slate-400">
        Suspicious URL
      </label>
      <div className="flex items-center gap-2 rounded-xl border border-navy-600 bg-navy-850 px-3 focus-within:border-primary-500 focus-within:ring-2 focus-within:ring-primary-500/30">
        <Link2 className="h-4 w-4 shrink-0 text-slate-500" />
        <input
          ref={inputRef}
          id="url-input"
          type="url"
          inputMode="url"
          placeholder="https://example-investment-page.net/join"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onBlur={() => setTouched(true)}
          className="w-full bg-transparent py-2.5 text-sm text-slate-100 placeholder:text-slate-500 focus:outline-none"
          aria-invalid={invalid}
          aria-describedby={invalid ? 'url-error' : undefined}
        />
        {value && (
          <button
            onClick={() => {
              onChange('');
              setTouched(false);
              inputRef.current?.focus();
            }}
            className="inline-flex shrink-0 items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium text-slate-400 transition-colors hover:text-white"
            aria-label="Clear URL"
          >
            <Trash2 className="h-3.5 w-3.5" /> Clear
          </button>
        )}
      </div>
      {invalid && (
        <p id="url-error" role="alert" className="mt-2 text-xs text-danger-300">
          Enter a complete URL including http:// or https://
        </p>
      )}
      <button
        onClick={() => {
          setTouched(true);
          if (isValidUrl(value)) onAnalyse();
        }}
        disabled={!isValidUrl(value) || busy}
        className="btn-primary mt-4 w-full"
      >
        <Radar className="h-4 w-4" /> {busy ? 'Analysing…' : 'Analyse URL'}
      </button>
    </div>
  );
}
