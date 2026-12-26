import { Trash2, Radar } from 'lucide-react';

interface TextInputProps {
  value: string;
  onChange: (v: string) => void;
  onAnalyse: () => void;
  busy?: boolean;
  maxChars?: number;
}

export default function TextInput({ value, onChange, onAnalyse, busy = false, maxChars = 10000 }: TextInputProps) {
  const over = value.length > maxChars;

  return (
    <div>
      <label htmlFor="text-input" className="mb-2 block text-xs font-medium uppercase tracking-wider text-slate-400">
        Message or claim text
      </label>
      <textarea
        id="text-input"
        rows={7}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder="Paste a suspicious message, an investment claim, or a promotion you want investigated…"
        className="input resize-y font-body"
        aria-describedby="text-counter"
      />
      <div className="mt-2 flex items-center justify-between">
        <span id="text-counter" className={`text-xs ${over ? 'text-danger-300' : 'text-slate-500'}`} aria-live="polite">
          {value.length.toLocaleString()} / {maxChars.toLocaleString()} characters
        </span>
        {value.length > 0 && (
          <button
            onClick={() => onChange('')}
            className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium text-slate-400 transition-colors hover:text-white"
            aria-label="Clear text"
          >
            <Trash2 className="h-3.5 w-3.5" /> Clear
          </button>
        )}
      </div>
      <button onClick={onAnalyse} disabled={value.trim().length === 0 || over || busy} className="btn-primary mt-3 w-full">
        <Radar className="h-4 w-4" /> {busy ? 'Analysing…' : 'Analyse Text'}
      </button>
    </div>
  );
}
