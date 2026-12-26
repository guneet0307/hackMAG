import { Info, Database, Server } from 'lucide-react';
import PageHeader from '@/components/navigation/PageHeader';
import { isBackendConfigured, API_BASE_URL } from '@/services/api';

export default function Settings() {
  const configured = isBackendConfigured();

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader
        title="Settings"
        subtitle="Integration status for the analysis backend. This build is frontend-only; analysis runs on a separate FastAPI service maintained by your teammate."
        breadcrumbs={[{ label: 'Dashboard', to: '/dashboard' }, { label: 'Settings' }]}
      />

      <div className="space-y-5">
        <section className="card card-pad" aria-labelledby="api-status">
          <h2 id="api-status" className="flex items-center gap-2 text-base font-semibold">
            <Server className="h-4 w-4 text-primary-300" /> Backend connection
          </h2>
          <dl className="mt-4 space-y-2 text-sm">
            <div className="flex items-center justify-between rounded-lg border border-navy-700 bg-navy-850/70 px-3 py-2.5">
              <dt className="text-slate-400">Status</dt>
              <dd className={`badge ${configured ? 'bg-accent-500/15 text-accent-300 border border-accent-500/30' : 'bg-warning-400/15 text-warning-400 border border-warning-400/30'}`}>
                {configured ? 'URL configured · connection unverified' : 'URL not configured · demo mode'}
              </dd>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-navy-700 bg-navy-850/70 px-3 py-2.5">
              <dt className="text-slate-400">Base URL</dt>
              <dd className="font-mono text-xs text-slate-300">{configured ? API_BASE_URL : 'not set'}</dd>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-navy-700 bg-navy-850/70 px-3 py-2.5">
              <dt className="text-slate-400">Live connection check</dt>
              <dd className="text-xs text-slate-300">Not performed</dd>
            </div>
          </dl>
          <p className="mt-4 flex items-start gap-2 text-xs leading-relaxed text-slate-400">
            <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-accent-300" />
            A configured VITE_API_BASE_URL is only an address setting; it does not confirm that the service is running or reachable. This page does not perform a connection check.
            Currently supported input: chat-file upload. Screenshot, standalone URL, and pasted-text analysis are not yet supported.
          </p>
        </section>

        <section className="card card-pad" aria-labelledby="data-note">
          <h2 id="data-note" className="flex items-center gap-2 text-base font-semibold">
            <Database className="h-4 w-4 text-primary-300" /> Demonstration data
          </h2>
          <p className="mt-3 text-sm leading-relaxed text-slate-300">
            Static sample views use fabricated demonstration content: 150 example messages from 10 anonymised participants
            across a three-day window, with illustrative clusters, bursts, claims, and URLs. This sample is separate from
            any selected backend analysis result; pages identify their current data provenance.
          </p>
        </section>
      </div>
    </div>
  );
}
