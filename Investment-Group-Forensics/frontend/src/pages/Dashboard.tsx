import { Link } from 'react-router-dom';
import {
  MessageSquare, Megaphone, Zap, Repeat, Link2, Settings,
} from 'lucide-react';
import PageHeader from '@/components/navigation/PageHeader';
import MetricCard from '@/components/dashboard/MetricCard';
import { ActivityChart, DistributionChart, PromoOverTimeChart } from '@/components/charts/Charts';
import EmptyState from '@/components/common/EmptyState';
import { useInvestigation } from '@/context/InvestigationContext';
import { deriveInvestigationMetrics } from '@/utils/investigationMetrics';
import { isBackendAnalysisResponse } from '@/types/investigation';
import { getProvenanceBadgeClass, getProvenanceLabel } from '@/utils/provenance';
import RiskBreakdown from '@/components/dashboard/RiskBreakdown';
import RecentFindings from '@/components/dashboard/RecentFindings';

function UnavailableCard({ title, message }: { title: string; message: string }) {
  return (
    <div className="card card-pad">
      <h2 className="text-base font-semibold">{title}</h2>
      <p className="mt-3 text-sm text-slate-400">{message}</p>
    </div>
  );
}

export default function Dashboard() {
  const { investigation } = useInvestigation();

  if (!investigation) return (
    <div className="mx-auto max-w-7xl">
      <EmptyState
        title="No investigation selected"
        description="Upload and analyse a chat file to populate the dashboard."
        action={<Link to="/investigation" className="btn-primary mt-3">Start Investigation</Link>}
      />
    </div>
  );

  const metrics = deriveInvestigationMetrics(investigation);
  const backendResult = isBackendAnalysisResponse(investigation);
  const demoMode = !backendResult && investigation.source === 'synthetic-demo';
  const caseLabel = backendResult ? investigation.filename : investigation.investigationId;

  return (
    <div className="mx-auto max-w-7xl">
      <PageHeader
        title="Investigation Overview"
        subtitle={`Behavioural indicators for ${caseLabel}. ${demoMode ? 'Figures use synthetic demonstration data.' : 'Figures use the selected real analysis.'}`}
        breadcrumbs={[{ label: 'Dashboard', to: '/dashboard' }, { label: 'Overview' }]}
        actions={
          <>
            <span className={getProvenanceBadgeClass(investigation)}>{getProvenanceLabel(investigation)}</span>
            <Link to="/dashboard/settings" className="btn-ghost">
              <Settings className="h-4 w-4" /> Settings
            </Link>
          </>
        }
      />

      {!metrics.hasData && (
        <div className="mt-6">
          <EmptyState
            title="No message or signal records in this result"
            description="This selected investigation has no non-empty message or signal arrays. Present empty arrays are counted as 0; fields not included in the result are marked unavailable."
          />
        </div>
      )}

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
            <MetricCard label="Total Messages Analysed" value={metrics.totalMessages ?? 'Unavailable'} icon={MessageSquare} hint={metrics.totalMessages === null ? 'Unavailable: message records were not included.' : 'Messages in this result'} />
            <MetricCard label="Similar Promotional Messages" value={metrics.similarPromotionalMessages ?? 'Unavailable'} icon={Megaphone} hint={metrics.similarPromotionalMessages === null ? 'Unavailable: similarity-group records were not included.' : 'Sum of group message counts'} tone="danger" />
            <MetricCard label="Activity Bursts" value={metrics.activityBursts ?? 'Unavailable'} icon={Zap} hint={metrics.activityBursts === null ? 'Unavailable: burst records were not included.' : 'Burst records in this result'} tone="warning" />
            <MetricCard label="Recurring Claims" value={metrics.recurringClaims ?? 'Unavailable'} icon={Repeat} hint={metrics.recurringClaims === null ? 'Unavailable: claim records were not included.' : 'Claim records in this result'} tone="warning" />
            <MetricCard label="URL Indicators" value={metrics.urlIndicators ?? 'Unavailable'} icon={Link2} hint={metrics.urlIndicators === null ? 'Unavailable: URL records were not included.' : 'URL records in this result'} tone="danger" />
          </div>

          <div className="mt-6 grid gap-5 md:grid-cols-2">
            {backendResult ? (
              <div className="card card-pad">
                <h2 className="text-base font-semibold">Overall Risk Indicator</h2>
                <p className="mt-3 font-display text-3xl font-semibold text-white">{investigation.overall_score} / {investigation.max_possible_score}</p>
                <p className="mt-2 text-sm text-slate-400">Risk level: {investigation.risk_level}</p>
                {(() => {
                  const score = Number(investigation.overall_score);
                  const assessment = score <= 29
                    ? { label: 'RECOMMENDED', title: 'Lower-risk assessment', style: 'border-success-500/40 bg-success-500/10 text-success-300' }
                    : score <= 59
                      ? { label: 'CAUTION', title: 'Moderate-risk assessment', style: 'border-warning-400/40 bg-warning-400/10 text-warning-300' }
                      : { label: 'NOT RECOMMENDED', title: 'High-risk assessment', style: 'border-danger-500/40 bg-danger-500/10 text-danger-300' };
                  const categories = investigation.categories ?? {};
                  const activeSignals = Object.entries(categories)
                    .filter(([, value]) => Number(value?.score ?? 0) > 0)
                    .map(([name]) => ({
                      similarity: 'Repeated promotional activity',
                      bursts: 'Coordinated activity bursts',
                      claims: 'Suspicious investment claims',
                      links: 'Suspicious links',
                    }[name] ?? name));
                  return (
                    <div className={`mt-4 rounded-xl border p-4 ${assessment.style}`}>
                      <p className="text-xs font-semibold uppercase tracking-wider">Assessment result</p>
                      <p className="mt-1 font-display text-2xl font-bold">{assessment.label}</p>
                      <p className="mt-1 text-sm font-semibold">{assessment.title}</p>
                      <p className="mt-2 text-xs leading-relaxed">
                        {assessment.label === 'RECOMMENDED'
                          ? 'The available evidence does not currently show substantial suspicious activity. Continue independent verification.'
                          : assessment.label === 'CAUTION'
                            ? 'The available evidence shows notable indicators that warrant caution and independent verification.'
                            : 'The available evidence shows substantial suspicious activity and this source should not be relied on for investment recommendations without further independent verification.'}
                      </p>
                      {activeSignals.length > 0 && (
                        <p className="mt-2 text-xs leading-relaxed">
                          Main contributing signals: {activeSignals.join(', ')}.
                        </p>
                      )}
                      <p className="mt-2 text-xs leading-relaxed">This is an assessment of the group/investigation, not personal financial advice.</p>
                    </div>
                  );
                })()}
                <p className="mt-4 text-xs leading-relaxed text-slate-500">{investigation.explanation}</p>
                <p className="mt-3 text-xs leading-relaxed text-slate-500">{investigation.disclaimer}</p>
              </div>
            ) : (
              <UnavailableCard title="Overall Risk Indicator" message="Unavailable: the selected result does not include an overall risk score or level." />
            )}
            {backendResult ? (
              <RiskBreakdown distribution={metrics.riskDistribution} />
            ) : (
              <UnavailableCard title="Risk Distribution" message="Demo distribution is available only through the selected synthetic investigation." />
            )}
            <div className="card card-pad md:col-span-2">
              <div className="mb-2 flex items-center justify-between">
                <h2 className="text-base font-semibold">Message Distribution</h2>
                {demoMode && <span className="mock-banner">Synthetic</span>}
              </div>
              <p className="mb-2 text-xs text-slate-500">Normal and promotional message counts per sender; claim-category messages are excluded.</p>
              {metrics.messageDistribution?.length ? <DistributionChart data={metrics.messageDistribution} /> : <p className="py-10 text-center text-sm text-slate-400">Unavailable: sender/message records were not returned or contain no usable analyzed messages.</p>}
            </div>
          </div>

          <div className="mt-6 grid items-start gap-5 lg:grid-cols-2">
            <div className="card card-pad">
              <h2 className="text-base font-semibold">Message Activity</h2>
              <p className="mb-3 text-xs text-slate-500">Messages per hour, grouped by UTC timestamp.</p>
              {metrics.messageActivity?.length ? (
                <div className="mt-4 h-[260px] w-full overflow-hidden" role="img" aria-label="Message activity chart">
                  <ActivityChart data={metrics.messageActivity} />
                </div>
              ) : <p className="py-10 text-center text-sm text-slate-400">Unavailable: no usable backend message timestamps are available for this chart.</p>}
            </div>
            {backendResult ? (
              <div className="card card-pad">
                <h2 className="text-base font-semibold">Risk Category Breakdown</h2>
                {metrics.categoryCounts.length ? (
                  <ul className="mt-5 space-y-3">
                    {metrics.categoryCounts.map((row) => (
                      <li key={row.label} className="flex items-center justify-between gap-4 rounded-xl border border-navy-700/70 px-3 py-2 text-sm">
                        <span className="text-slate-300">{row.label}</span>
                        <span className="font-semibold text-white">{row.count}</span>
                      </li>
                    ))}
                  </ul>
                ) : <p className="mt-5 text-sm text-slate-400">No backend category evidence is available.</p>}
              </div>
            ) : (
              <UnavailableCard title="Risk Category Breakdown" message="Demo category breakdown is not substituted for real investigations." />
            )}
            <div className="card card-pad">
              <h2 className="text-base font-semibold">Promotional Activity Over Time</h2>
              <p className="mb-3 text-xs text-slate-500">All messages vs category=promotional per UTC hour. Claim-category messages count only in total.</p>
              {metrics.promotionalActivity?.length ? <div className="h-[260px]"><PromoOverTimeChart data={metrics.promotionalActivity} /></div> : <p className="py-10 text-center text-sm text-slate-400">Unavailable: no usable backend message timestamps are available for this chart.</p>}
            </div>
            {backendResult ? (
              <RecentFindings findings={metrics.recentFindings} />
            ) : (
              <UnavailableCard title="Recent Findings" message="Demo findings are not substituted for real investigations." />
            )}
          </div>
    </div>
  );
}
