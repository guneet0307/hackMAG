import { useNavigate } from 'react-router-dom';
import { ArrowRight, Clock, Tag } from 'lucide-react';
import type { Finding } from '@/types/investigation';
import { formatDateTime, riskStyles } from '@/utils/format';
import EmptyState from '@/components/common/EmptyState';

export default function RecentFindings({ findings }: { findings: Finding[] }) {
  const navigate = useNavigate();

  if (findings.length === 0) {
    return <EmptyState title="No suspicious findings detected" description="No suspicious findings detected in this investigation." />;
  }

  return (
    <div className="card card-pad">
      <div className="mb-4 flex items-center justify-between">
        <h2 className="text-base font-semibold">Recent Findings</h2>
      </div>
      <ul className="space-y-3">
        {findings.map((f) => (
          <li key={f.id} className="rounded-xl border border-navy-700/70 bg-navy-850/70 p-4 transition-colors hover:border-primary-500/40">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <h3 className="text-sm font-semibold text-white">{f.title}</h3>
              <span className={`badge ${riskStyles[f.risk]}`}>{f.risk === 'critical' ? 'Critical' : f.risk === 'high' ? 'High' : f.risk === 'medium' ? 'Medium' : 'Low'}</span>
            </div>
            <div className="mt-2 flex flex-wrap items-center gap-3 text-xs text-slate-400">
              <span className="inline-flex items-center gap-1">
                <Tag className="h-3 w-3" /> {f.category}
              </span>
              {f.sender && <span>Sender: {f.sender}</span>}
              {f.timestamp && (
                <span className="inline-flex items-center gap-1">
                  <Clock className="h-3 w-3" /> {formatDateTime(f.timestamp)}
                </span>
              )}
            </div>
            <p className="mt-2 text-sm leading-relaxed text-slate-300">{f.evidence}</p>
            <button
              onClick={() => navigate('/crowd-signals')}
              className="mt-3 inline-flex items-center gap-1.5 text-xs font-semibold text-primary-300 transition-colors hover:text-primary-200"
              aria-label={`View details for finding: ${f.title}`}
            >
              View Details <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
