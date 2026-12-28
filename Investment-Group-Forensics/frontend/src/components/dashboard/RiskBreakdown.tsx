export interface DistributionRow {
  label: string;
  range: string;
  count: number;
  color: string;
}

export default function RiskBreakdown({ distribution }: { distribution: DistributionRow[] }) {
  const total = distribution.reduce((s, r) => s + r.count, 0) || 1;
  const hasRows = distribution.some((row) => row.count > 0);

  return (
    <div className="card card-pad">
      <h2 className="text-base font-semibold">Risk Distribution</h2>
      {!hasRows && <p className="mt-5 text-sm text-slate-400">No severity records are available.</p>}
      <ul className="mt-5 space-y-4">
        {distribution.map((row) => (
          <li key={row.label}>
            <div className="mb-1.5 flex items-center justify-between text-sm">
              <span className="flex items-center gap-2 text-slate-300">
                <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: row.color }} />
                {row.label}
              </span>
              <span className="font-semibold text-white">{row.count}</span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-navy-700">
              <div
                className="h-full rounded-full transition-all duration-700"
                style={{ width: `${Math.round((row.count / total) * 100)}%`, backgroundColor: row.color }}
              />
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
