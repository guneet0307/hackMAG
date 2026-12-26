import { AlertTriangle, RefreshCw } from 'lucide-react';

interface ErrorStateProps {
  title?: string;
  message: string;
  onRetry?: () => void;
}

export default function ErrorState({ title = 'Something went wrong', message, onRetry }: ErrorStateProps) {
  return (
    <div
      role="alert"
      className="flex min-h-[240px] w-full flex-col items-center justify-center gap-3 rounded-2xl border border-danger-500/30 bg-danger-500/5 p-10 text-center"
    >
      <AlertTriangle className="h-8 w-8 text-danger-400" />
      <h3 className="text-base font-semibold text-white">{title}</h3>
      <p className="max-w-md text-sm text-slate-400">{message}</p>
      {onRetry && (
        <button onClick={onRetry} className="btn-ghost mt-1">
          <RefreshCw className="h-4 w-4" />
          Try again
        </button>
      )}
    </div>
  );
}
