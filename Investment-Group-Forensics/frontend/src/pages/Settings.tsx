import { useCallback, useEffect, useState } from 'react';
import { Info, Database, Server, RefreshCw } from 'lucide-react';
import PageHeader from '@/components/navigation/PageHeader';
import { isBackendConfigured, API_BASE_URL } from '@/services/api';

export default function Settings() {
  const configured = isBackendConfigured();
  const [connection, setConnection] = useState<'idle' | 'loading' | 'connected' | 'failed'>('idle');
  const [connectionDetail, setConnectionDetail] = useState('');
  const healthUrl = configured ? `${API_BASE_URL.replace(/\/$/, '')}/health` : '';

  const checkConnection = useCallback(async () => {
    if (!configured) {
      setConnection('failed');
      setConnectionDetail('Backend URL is not configured.');
      return;
    }
    setConnection('loading');
    setConnectionDetail('');
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 10000);
    try {
      const response = await fetch(healthUrl, { signal: controller.signal });
      if (!response.ok) throw new Error(`Health endpoint returned HTTP ${response.status}.`);
      const payload = await response.json() as { status?: string };
      if (payload.status !== 'healthy') throw new Error('Health endpoint returned an unexpected response.');
      setConnection('connected');
      setConnectionDetail('Health endpoint responded successfully.');
    } catch (error) {
      setConnection('failed');
      setConnectionDetail(error instanceof Error ? error.message : 'Backend health check failed.');
    } finally {
      window.clearTimeout(timeout);
    }
  }, [configured, healthUrl]);

  useEffect(() => {
    if (configured) void checkConnection();
  }, [configured, checkConnection]);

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
              <dd className={`badge ${
                connection === 'connected'
                  ? 'bg-success-500/15 text-success-300 border border-success-500/30'
                  : connection === 'failed'
                    ? 'bg-danger-500/15 text-danger-300 border border-danger-500/30'
                    : 'bg-warning-400/15 text-warning-400 border border-warning-400/30'
              }`}>
                {connection === 'loading' ? 'Checking…' : connection === 'connected' ? 'Connected' : connection === 'failed' ? 'Not Connected' : 'Not Checked'}
              </dd>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-navy-700 bg-navy-850/70 px-3 py-2.5">
              <dt className="text-slate-400">Base URL</dt>
              <dd className="font-mono text-xs text-slate-300">{configured ? API_BASE_URL : 'not set'}</dd>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-navy-700 bg-navy-850/70 px-3 py-2.5">
              <dt className="text-slate-400">Live connection check</dt>
              <dd className="text-xs text-slate-300">{healthUrl || 'No endpoint configured'}</dd>
            </div>
          </dl>
          <button onClick={() => void checkConnection()} disabled={connection === 'loading' || !configured} className="btn-primary mt-4">
            <RefreshCw className={`h-4 w-4 ${connection === 'loading' ? 'animate-spin' : ''}`} /> Check Connection
          </button>
          <p className="mt-4 flex items-start gap-2 text-xs leading-relaxed text-slate-400">
            <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-accent-300" />
            {connectionDetail || 'Connection status is determined by requesting the configured backend /health endpoint.'}
          </p>
        </section>

        <section className="card card-pad" aria-labelledby="input-note">
          <h2 id="input-note" className="flex items-center gap-2 text-base font-semibold">
            <Database className="h-4 w-4 text-primary-300" /> Input capabilities
          </h2>
          <ul className="mt-3 space-y-2 text-sm text-slate-300">
            <li><strong>Supported:</strong> WhatsApp .txt and Telegram .json/.html/.htm chat upload, pasted-text analysis, and public webpage URL analysis.</li>
            <li><strong>Screenshot:</strong> supported only when the backend OCR/Tesseract dependencies and OCR service are available.</li>
            <li><strong>Privacy:</strong> URL analysis only uses the backend's public HTTP(S) webpage workflow; private/internal destinations are rejected.</li>
          </ul>
        </section>
      </div>
    </div>
  );
}
