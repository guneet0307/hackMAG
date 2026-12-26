import { AlertTriangle, CheckCircle2, Info, X } from 'lucide-react';
import { useInvestigation } from '@/context/InvestigationContext';

const styles = {
  success: 'border-success-500/40 bg-success-500/10 text-success-400',
  error: 'border-danger-500/40 bg-danger-500/10 text-danger-300',
  info: 'border-accent-500/40 bg-accent-500/10 text-accent-300',
} as const;

const icons = {
  success: CheckCircle2,
  error: AlertTriangle,
  info: Info,
} as const;

export default function ToastNotification() {
  const { toasts, dismissToast } = useInvestigation();

  return (
    <div className="pointer-events-none fixed bottom-4 right-4 z-[70] flex w-full max-w-sm flex-col gap-2 px-4 sm:px-0" aria-live="polite">
      {toasts.map((toast) => {
        const Icon = icons[toast.kind];
        return (
          <div
            key={toast.id}
            className={`pointer-events-auto flex items-start gap-2.5 rounded-xl border p-3.5 text-sm shadow-card backdrop-blur-md animate-fade-up ${styles[toast.kind]}`}
            role="status"
          >
            <Icon className="mt-0.5 h-4 w-4 shrink-0" />
            <span className="flex-1 text-slate-100">{toast.message}</span>
            <button
              onClick={() => dismissToast(toast.id)}
              className="rounded p-0.5 text-slate-400 transition-colors hover:text-white"
              aria-label="Dismiss notification"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
