import { Inbox } from 'lucide-react';

interface EmptyStateProps {
  title: string;
  description?: string;
  action?: React.ReactNode;
}

export default function EmptyState({ title, description, action }: EmptyStateProps) {
  return (
    <div className="flex min-h-[240px] w-full flex-col items-center justify-center gap-2 rounded-2xl border border-dashed border-navy-600 bg-navy-900/40 p-10 text-center">
      <Inbox className="h-8 w-8 text-slate-500" />
      <h3 className="text-base font-semibold text-white">{title}</h3>
      {description && <p className="max-w-sm text-sm text-slate-400">{description}</p>}
      {action}
    </div>
  );
}
