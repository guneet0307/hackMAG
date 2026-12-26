interface RiskScoreCardProps {
  score: number;
  level: string;
}

export default function RiskScoreCard({ score, level }: RiskScoreCardProps) {
  const stroke = score >= 76 ? '#ef4444' : score >= 51 ? '#f97316' : score >= 26 ? '#f59e0b' : '#22c55e';
  const radius = 70;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference * (1 - score / 100);

  return (
    <div className="card card-pad flex flex-col items-center justify-center gap-3 text-center">
      <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-400">Overall Risk Indicator</h2>
      <div className="relative h-44 w-44">
        <svg viewBox="0 0 180 180" className="h-full w-full -rotate-90" role="img" aria-label={`Overall risk score ${score} of 100, ${level}`}>
          <circle cx="90" cy="90" r={radius} fill="none" stroke="#1a2a4f" strokeWidth="14" />
          <circle
            cx="90"
            cy="90"
            r={radius}
            fill="none"
            stroke={stroke}
            strokeWidth="14"
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={offset}
            style={{ transition: 'stroke-dashoffset 1s ease-out' }}
          />
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span className="font-display text-4xl font-bold text-white">{score}</span>
          <span className="text-xs text-slate-400">of 100</span>
        </div>
      </div>
      <span className="badge" style={{ color: stroke, borderColor: stroke, backgroundColor: `${stroke}1f`, border: `1px solid ${stroke}55` }}>
        {level} indicators
      </span>
      <p className="max-w-xs text-xs leading-relaxed text-slate-500">
        A composite of observed behavioural patterns. This is an investigative indicator only \u2014 it does not label any
        individual or group as fraudulent.
      </p>
    </div>
  );
}
