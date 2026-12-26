import type { LucideIcon } from 'lucide-react';

interface MetricCardProps {
  label: string;
  value: string | number;
  icon: LucideIcon;
  hint?: string;
  tone?: 'default' | 'warning' | 'danger' | 'success';
}

const toneRing = {
  default: 'from-primary-600/20 to-accent-500/10 text-primary-300',
  warning: 'from-warning-500/20 to-warning-400/10 text-warning-400',
  danger: 'from-danger-500/20 to-danger-400/10 text-danger-300',
  success: 'from-success-500/20 to-success-400/10 text-success-400',
};

export default function MetricCard({ label, value, icon: Icon, hint, tone = 'default' }: MetricCardProps) {
  return (
    <div className="card card-pad flex min-h-[132px] items-start gap-3 sm:gap-4 transition-transform duration-200 hover:-translate-y-0.5">
      <span className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl sm:h-11 sm:w-11 bg-gradient-to-br ${toneRing[tone]}`}>
        <Icon className="h-5 w-5" />
      </span>
      <div className="min-w-0 flex-1">
        <p className="break-words text-[11px] font-medium uppercase leading-5 tracking-wider text-slate-400 sm:text-xs">{label}</p>
        <p className="mt-1 font-display text-2xl font-semibold text-white">{value}</p>
        {hint && <p className="mt-1 break-words text-xs leading-relaxed text-slate-500">{hint}</p>}
      </div>
    </div>
  );
}
