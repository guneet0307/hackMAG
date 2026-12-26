import { Loader2 } from 'lucide-react';

interface LoadingStateProps {
  label?: string;
  fullHeight?: boolean;
}

export default function LoadingState({ label = 'Loading investigation data\u2026', fullHeight = false }: LoadingStateProps) {
  return (
    <div
      className={`flex flex-col items-center justify-center gap-3 rounded-2xl border border-navy-700/70 bg-navy-900/60 ${
        fullHeight ? 'min-h-[50vh]' : 'min-h-[240px]'
      } w-full p-10`}
      role="status"
      aria-live="polite"
    >
      <Loader2 className="h-8 w-8 animate-spin text-primary-400" />
      <p className="text-sm text-slate-400">{label}</p>
    </div>
  );
}
