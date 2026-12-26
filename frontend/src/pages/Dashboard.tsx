import { Link } from 'react-router-dom';
import {
  MessageSquare, Megaphone, Zap, Repeat, Link2, Settings,
} from 'lucide-react';
import PageHeader from '@/components/navigation/PageHeader';
import MetricCard from '@/components/dashboard/MetricCard';
import RiskBreakdown from '@/components/dashboard/RiskBreakdown';
import RecentFindings from '@/components/dashboard/RecentFindings';
import { ActivityChart, DistributionChart, PromoOverTimeChart, RiskChart } from '@/components/charts/Charts';
import EmptyState from '@/components/common/EmptyState';
import { useInvestigation } from '@/context/InvestigationState';
import { deriveInvestigationMetrics } from '@/utils/investigationMetrics';
import { isBackendAnalysisResponse } from '@/types/investigation';
import { getProvenanceBadgeClass, getProvenanceLabel } from '@/utils/provenance';
import { getSyntheticDemoInvestigation } from '@/services/investigationService';

function UnavailableCard({ title, message }: { title: string; message: string }) {
  return (
    <div className="card card-pad">
      <h2 className="text-base font-semibold">{title}</h2>
      <p className="mt-3 text-sm text-slate-400">{message}</p>
    </div>
  );
}

export default function Dashboard() {
  const { investigation, setInvestigation } = useInvestigation();

  if (!investigation) return (
    <div className="mx-auto max-w-7xl">
      <EmptyState
        title="No investigation selected"
        description="Run a chat-file analysis or load the synthetic demonstration investigation to explore the dashboard and related views."
        action={<button onClick={() => setInvestigation(getSyntheticDemoInvestigation())} className="btn-primary mt-3">Load Demo Investigation</button>}
      />
    </div>
  );

  const metrics = deriveInvestigationMetrics(investigation);
  const backendResult = isBackendAnalysisResponse(investigation);
  const demoMode = !backendResult && investigation.source === 'synthetic-demo';
  const caseLabel = backendResult
    ? (investigation.restored ? 'previous-investigation (restored)' : investigation.filename)
    : investigation.investigationId;

  return (
    <div className="mx-auto max-w-7xl">
      <PageHeader
        title="Investigation Overview"
        subtitle={`Behavioural indicators for ${caseLabel}. ${demoMode ? 'Figures use synthetic demonstration data.' : 'Figures use the selected backend response.'}`}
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
            <MetricCard
              label="Total Messages Analysed"
              value={metrics.totalMessages ?? 'Unavailable'}
              icon={MessageSquare}
              hint={metrics.totalMessages === null
                ? 'Unavailable: message records were not included.'
                : backendResult
                  ? `${metrics.totalMessages} in API response; ${metrics.normalizedMessageCount ?? 'unavailable'} retained after normalization`
                  : 'Messages in this result'}
            />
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
                <p className="mt-4 text-xs leading-relaxed text-slate-500">{investigation.explanation}</p>
                <p className="mt-3 text-xs leading-relaxed text-slate-500">{investigation.disclaimer}</p>
              </div>
            ) : (
              <UnavailableCard title="Overall Risk Indicator" message="Unavailable: the selected result does not include an overall risk score or level." />
            )}
            {metrics.riskDistribution
              ? <RiskBreakdown distribution={metrics.riskDistribution} />
              : <UnavailableCard title="Risk Distribution" message="Unavailable: per-message severity grades were not included in the selected result." />}
            <div className="card card-pad md:col-span-2">
              <div className="mb-2 flex items-center justify-between">
                <h2 className="text-base font-semibold">Message Distribution</h2>
                {demoMode && <span className="mock-banner">Synthetic</span>}
              </div>
              <p className="mb-2 text-xs text-slate-500">Normal and promotional message counts per sender; claim-category messages are excluded.</p>
              {metrics.messageDistribution?.length ? <DistributionChart data={metrics.messageDistribution} /> : <p className="py-10 text-center text-sm text-slate-400">{metrics.messageDistribution ? 'No usable sender counts are available for this chart.' : 'Unavailable: message records were not returned, so sender distribution cannot be derived.'}</p>}
            </div>
          </div>

          <div className="mt-6 grid gap-5 lg:grid-cols-2">
            <div className="card card-pad">
              <h2 className="text-base font-semibold">Message Activity</h2>
              <p className="mb-3 text-xs text-slate-500">Messages per hour, grouped by UTC timestamp.</p>
              {metrics.messageActivity?.length ? <ActivityChart data={metrics.messageActivity} /> : <p className="py-10 text-center text-sm text-slate-400">{metrics.messageActivity ? 'No messages with usable timestamps are available for this chart.' : 'Unavailable: message records were not returned, so timestamped activity cannot be derived.'}</p>}
            </div>
            {metrics.riskCategoryBreakdown
              ? (
                <div className="card card-pad">
                  <h2 className="text-base font-semibold">Risk Category Breakdown</h2>
                  <p className="mb-2 text-xs text-slate-500">Counts come from the selected backend response; units vary by evidence category.</p>
                  <RiskChart
                    data={metrics.riskCategoryBreakdown.map(({ category, value, unit }) => ({
                      category: `${category} (${unit})`,
                      value,
                    }))}
                  />
                </div>
              )
              : <UnavailableCard title="Risk Category Breakdown" message="Unavailable: the selected result does not include analyzable risk-category evidence counts." />}
            <div className="card card-pad">
              <h2 className="text-base font-semibold">Promotional Activity Over Time</h2>
              <p className="mb-3 text-xs text-slate-500">All messages vs category=promotional per UTC hour. Claim-category messages count only in total.</p>
              {metrics.promotionalActivity?.length ? <PromoOverTimeChart data={metrics.promotionalActivity} /> : <p className="py-10 text-center text-sm text-slate-400">{metrics.promotionalActivity ? 'No messages with usable timestamps are available for this chart.' : 'Unavailable: message records were not returned, so promotional activity cannot be derived.'}</p>}
            </div>
            {metrics.recentFindings
              ? <RecentFindings findings={metrics.recentFindings} />
              : <UnavailableCard title="Recent Findings" message="Unavailable: timestamped message grades were not included in the selected result." />}
          </div>
    </div>
  );
}
