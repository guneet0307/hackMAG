import { useCallback, useRef, useState } from 'react';
import { FileText, UploadCloud, X, Loader2 } from 'lucide-react';
import { formatBytes } from '@/utils/format';

interface FileDropzoneProps {
  accept: string;
  label: string;
  hint: string;
  file: File | null;
  onFile: (f: File | null) => void;
  validate?: (f: File) => string | null;
  preview?: boolean;
  uploading?: boolean;
}

export default function FileDropzone({
  accept,
  label,
  hint,
  file,
  onFile,
  validate,
  preview = false,
  uploading = false,
}: FileDropzoneProps) {
  const [dragOver, setDragOver] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const handleFile = useCallback(
    (f: File | undefined | null) => {
      if (!f) return;
      const err = validate?.(f) ?? null;
      setError(err);
      onFile(err ? null : f);
      if (!err && inputRef.current) inputRef.current.value = '';
    },
    [onFile, validate],
  );

  return (
    <div>
      <div
        role="button"
        tabIndex={0}
        aria-label={label}
        onClick={() => inputRef.current?.click()}
        onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && inputRef.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragOver(false);
          handleFile(e.dataTransfer.files?.[0]);
        }}
        className={`flex cursor-pointer flex-col items-center justify-center gap-2 rounded-2xl border-2 border-dashed p-8 text-center transition-colors ${
          dragOver ? 'border-primary-400 bg-primary-600/10' : 'border-navy-600 bg-navy-850/50 hover:border-primary-500/50'
        }`}
      >
        <UploadCloud className={`h-8 w-8 ${dragOver ? 'text-primary-300' : 'text-slate-500'}`} />
        <p className="text-sm font-medium text-slate-200">{label}</p>
        <p className="text-xs text-slate-500">{hint}</p>
        <input
          ref={inputRef}
          type="file"
          accept={accept}
          className="hidden"
          onChange={(e) => handleFile(e.target.files?.[0])}
        />
      </div>

      {error && (
        <p role="alert" className="mt-2 rounded-lg border border-danger-500/40 bg-danger-500/10 px-3 py-2 text-xs text-danger-300">
          {error}
        </p>
      )}

      {uploading && (
        <div className="mt-3" role="status" aria-live="polite">
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-navy-700" aria-hidden="true">
            <div className="h-full w-1/3 animate-pulse rounded-full bg-primary-500" />
          </div>
          <p className="mt-1 flex items-center gap-1.5 text-xs text-slate-400">
            <Loader2 className="h-3 w-3 animate-spin" /> Uploading and processing…
          </p>
        </div>
      )}

      {file && (
        <div className="mt-3 flex items-center gap-3 rounded-xl border border-navy-700 bg-navy-850 p-3">
          {preview ? (
            <img src={URL.createObjectURL(file)} alt={`Preview of ${file.name}`} className="h-14 w-14 rounded-lg object-cover" />
          ) : (
            <span className="flex h-11 w-11 items-center justify-center rounded-lg bg-primary-600/20 text-primary-300">
              <FileText className="h-5 w-5" />
            </span>
          )}
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium text-white">{file.name}</p>
            <p className="text-xs text-slate-500">{formatBytes(file.size)}</p>
          </div>
          <button
            onClick={(e) => {
              e.stopPropagation();
              onFile(null);
              setError(null);
            }}
            className="rounded-lg p-1.5 text-slate-400 transition-colors hover:bg-danger-500/15 hover:text-danger-300"
            aria-label={`Remove ${file.name}`}
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      )}
    </div>
  );
}
