import { useEffect, useState } from 'react';
import { Info, Database, Server } from 'lucide-react';
import PageHeader from '@/components/navigation/PageHeader';
import { isBackendConfigured, API_BASE_URL } from '@/services/api';
import { checkBackendHealth } from '@/services/investigationService';

export default function Settings() {
  const configured = isBackendConfigured();
  const [healthStatus, setHealthStatus] = useState<'checking' | 'healthy' | 'unreachable'>(
    configured ? 'checking' : 'unreachable',
  );

  useEffect(() => {
    if (!configured) return;
    let active = true;
    void checkBackendHealth()
      .then((health) => {
        if (active) setHealthStatus(health.status === 'healthy' ? 'healthy' : 'unreachable');
      })
      .catch(() => {
        if (active) setHealthStatus('unreachable');
      });
    return () => {
      active = false;
    };
  }, [configured]);

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader
        title="Settings"
        subtitle="Connection status and data provenance for the FastAPI analysis backend."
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
                {configured ? 'URL configured' : 'URL not configured · demo mode'}
              </dd>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-navy-700 bg-navy-850/70 px-3 py-2.5">
              <dt className="text-slate-400">Base URL</dt>
              <dd className="font-mono text-xs text-slate-300">{configured ? API_BASE_URL : 'not set'}</dd>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-navy-700 bg-navy-850/70 px-3 py-2.5">
              <dt className="text-slate-400">Live connection check</dt>
              <dd className="text-xs text-slate-300">
                {healthStatus === 'checking' ? 'Checking…' : healthStatus === 'healthy' ? 'Healthy' : 'Unreachable'}
              </dd>
            </div>
          </dl>
          <p className="mt-4 flex items-start gap-2 text-xs leading-relaxed text-slate-400">
            <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-accent-300" />
            A configured VITE_API_BASE_URL enables live chat, screenshot, URL, and pasted-text requests. The live status above is checked against GET /health.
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
