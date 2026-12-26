interface DistributionRow {
  label: string;
  range?: string;
  count: number;
  color: string;
}

export default function RiskBreakdown({ distribution }: { distribution: DistributionRow[] }) {
  const total = distribution.reduce((s, r) => s + r.count, 0) || 1;

  return (
    <div className="card card-pad">
      <h2 className="text-base font-semibold">Risk Distribution</h2>
      <p className="mt-1 text-xs text-slate-500">How findings spread across indicator severity bands.</p>
      <ul className="mt-5 space-y-4">
        {distribution.map((row) => (
          <li key={row.label}>
            <div className="mb-1.5 flex items-center justify-between text-sm">
              <span className="flex items-center gap-2 text-slate-300">
                <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: row.color }} />
                {row.label}
                {row.range && <span className="text-xs text-slate-500">({row.range})</span>}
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
