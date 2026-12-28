import { useMemo, useState } from 'react';
import { ChevronDown, Copy, Link2, MessageSquare, Megaphone, Quote, ShieldAlert, Zap } from 'lucide-react';
import PageHeader from '@/components/navigation/PageHeader';
import { formatDateTime, riskStyles } from '@/utils/format';
import EmptyState from '@/components/common/EmptyState';
import { useInvestigation } from '@/context/InvestigationContext';
import { isBackendAnalysisResponse } from '@/types/investigation';
import { getProvenanceBadgeClass, getProvenanceLabel } from '@/utils/provenance';
import { normalizeBackendResponse } from '@/services/investigationService';

type Filter = 'all' | 'promo' | 'claims' | 'bursts' | 'urls';

const FILTERS: { id: Filter; label: string }[] = [
  { id: 'all', label: 'All findings' },
  { id: 'promo', label: 'Promotional messages' },
  { id: 'claims', label: 'Investment claims' },
  { id: 'bursts', label: 'Activity bursts' },
  { id: 'urls', label: 'URL indicators' },
];

function Expandable({ id, children }: { id: string; children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <div>
      <button
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-controls={id}
        className="mt-3 inline-flex items-center gap-1.5 text-xs font-semibold text-primary-300 transition-colors hover:text-primary-200"
      >
        <ChevronDown className={`h-4 w-4 transition-transform ${open ? 'rotate-180' : ''}`} />
        {open ? 'Hide evidence' : 'Show evidence'}
      </button>
      {open && <div id={id} className="mt-3 animate-fade-up">{children}</div>}
    </div>
  );
}

export default function CrowdSignals() {
  const [filter, setFilter] = useState<Filter>('all');
  const { investigation } = useInvestigation();
  const demoInvestigation = investigation && !isBackendAnalysisResponse(investigation) ? investigation : null;
  const backendResult = investigation ? isBackendAnalysisResponse(investigation) : false;
  const normalized = investigation && isBackendAnalysisResponse(investigation)
    ? (investigation.normalized ?? normalizeBackendResponse(investigation).normalized)
    : undefined;
  const similarityGroups = demoInvestigation?.similarityGroups ?? normalized?.similarityGroups ?? [];
  const investmentClaims = demoInvestigation?.claims ?? normalized?.claims ?? [];
  const activityBursts = demoInvestigation?.bursts ?? normalized?.bursts ?? [];
  const sharedUrls = demoInvestigation?.urls ?? normalized?.urls ?? [];
  const hasSignals = similarityGroups.length + investmentClaims.length + activityBursts.length + sharedUrls.length > 0;

  const show = useMemo(
    () => ({
      promo: filter === 'all' || filter === 'promo',
      claims: filter === 'all' || filter === 'claims',
      bursts: filter === 'all' || filter === 'bursts',
      urls: filter === 'all' || filter === 'urls',
    }),
    [filter],
  );

  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader
        title="Crowd Signal Analysis"
        subtitle="Signal records available in the selected investigation: repeated wording, recurring claims, burst windows, and shared links. Patterns are indicators, not verdicts about individuals."
        breadcrumbs={[{ label: 'Dashboard', to: '/dashboard' }, { label: 'Crowd Signals' }]}
        actions={<span className={getProvenanceBadgeClass(investigation)}>{getProvenanceLabel(investigation)}</span>}
      />

      {/* Filters */}
      <div className="mb-6 flex flex-wrap gap-2" role="group" aria-label="Finding filters">
        {FILTERS.map((f) => (
          <button key={f.id} onClick={() => setFilter(f.id)} className={`chip ${filter === f.id ? 'chip-active' : ''}`} aria-pressed={filter === f.id}>
            {f.label}
          </button>
        ))}
      </div>

      {!hasSignals ? (
        <EmptyState
          title={investigation ? 'No crowd signals available' : 'No investigation selected'}
          description={backendResult ? 'No signal records were detected in the uploaded investigation.' : investigation ? 'No similarity groups, claims, bursts, or URL records are available in this selected result. Other result fields are not substituted.' : 'Run or select an investigation to view its crowd signal records.'}
        />
      ) : <div className="space-y-8">
        {/* A. Similar promotional messages */}
        {show.promo && (
          <section aria-labelledby="cs-similar">
            <h2 id="cs-similar" className="mb-3 flex items-center gap-2 text-lg font-semibold">
              <Megaphone className="h-5 w-5 text-primary-300" /> Similar promotional messages
            </h2>
            {similarityGroups.length === 0 ? <p className="card card-pad text-sm text-slate-400">No similar promotional message groups are available.</p> : <div className="grid gap-4 lg:grid-cols-2">
              {similarityGroups.map((g) => {
                return (
                  <article key={g.id} className="card card-pad">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <h3 className="text-sm font-semibold text-white">{g.label}</h3>
                      <span className={`badge ${riskStyles[g.risk]}`}>{g.similarity}% similar</span>
                    </div>
                    <p className="mt-2 rounded-xl border border-navy-700 bg-navy-850/70 p-3 text-sm italic leading-relaxed text-slate-300">
                      &ldquo;{g.preview}&rdquo;
                    </p>
                    <dl className="mt-3 grid grid-cols-2 gap-2 text-xs text-slate-400">
                      <div><dt className="inline text-slate-500">Senders: </dt><dd className="inline text-slate-300">{g.senders.join(', ')}</dd></div>
                      <div><dt className="inline text-slate-500">Related messages: </dt><dd className="inline text-slate-300">{g.messageCount}</dd></div>
                      <div><dt className="inline text-slate-500">First seen: </dt><dd className="inline text-slate-300">{formatDateTime(g.firstSeen)}</dd></div>
                      <div><dt className="inline text-slate-500">Last seen: </dt><dd className="inline text-slate-300">{formatDateTime(g.lastSeen)}</dd></div>
                    </dl>
                    <Expandable id={`ev-${g.id}`}>
                      <p className="rounded-xl border border-primary-500/30 bg-primary-600/10 p-3 text-xs leading-relaxed text-slate-300">
                        <ShieldAlert className="mb-1 h-4 w-4 text-primary-300" /> {g.evidence}
                      </p>
                      <ul className="mt-3 space-y-2">
                        {g.messages.map((m, i) => (
                          <li key={i} className="rounded-xl border border-navy-700 bg-navy-900 p-3">
                            <p className="flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
                              <span className="font-semibold text-slate-300">{m.sender}</span> · {formatDateTime(m.timestamp)}
                            </p>
                            <p className="mt-1 text-xs leading-relaxed text-slate-300">&ldquo;{m.content}&rdquo;</p>
                          </li>
                        ))}
                      </ul>
                    </Expandable>
                    <p className="mt-3 text-[11px] text-slate-500">
                      Related recurring claim: not provided for this group.
                    </p>
                  </article>
                );
              })}
            </div>}
          </section>
        )}

        {/* B + C. Testimonials & recurring claims */}
        {show.claims && (
          <section aria-labelledby="cs-claims">
            <h2 id="cs-claims" className="mb-3 flex items-center gap-2 text-lg font-semibold">
              <Quote className="h-5 w-5 text-warning-400" /> Repeated testimonials &amp; recurring claims
            </h2>
            {investmentClaims.length === 0 ? <p className="card card-pad text-sm text-slate-400">No recurring investment claims are available.</p> : <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {investmentClaims.map((c) => (
                <article key={c.id} className="card card-pad min-w-0">
                  <div className="flex min-w-0 items-start gap-3">
                    <h3 className="min-w-0 flex-1 break-words text-sm font-semibold leading-5 text-white">{c.claim}</h3>
                    <span className={`badge shrink-0 whitespace-nowrap ${riskStyles[c.risk]}`}>{c.occurrences}×</span>
                  </div>
                  <ul className="mt-3 space-y-3">
                    {(c.evidence?.length ? c.evidence : [{
                      message: c.example,
                      sender: c.senders.join(', ') || 'Unknown',
                      timestamp: c.timestamps?.[0],
                    }]).map((entry, index) => (
                      <li key={`${entry.timestamp ?? ''}-${entry.sender}-${entry.message}-${index}`} className="rounded-xl border border-navy-700 bg-navy-900 p-3">
                        <p className="text-xs leading-relaxed text-slate-300">&ldquo;{entry.message}&rdquo;</p>
                        <p className="mt-2 text-[11px] text-slate-500">
                          {entry.sender}{entry.timestamp ? ` · ${formatDateTime(entry.timestamp)}` : ''}
                        </p>
                        {entry.reasons?.length ? (
                          <p className="mt-2 text-[11px] leading-relaxed text-slate-400">{entry.reasons.join(' ')}</p>
                        ) : null}
                      </li>
                    ))}
                  </ul>
                </article>
              ))}
            </div>}
          </section>
        )}

        {/* D. Activity bursts */}
        {show.bursts && (
          <section aria-labelledby="cs-bursts">
            <h2 id="cs-bursts" className="mb-3 flex items-center gap-2 text-lg font-semibold">
              <Zap className="h-5 w-5 text-danger-400" /> Activity bursts
            </h2>
            {activityBursts.length === 0 ? <p className="card card-pad text-sm text-slate-400">No activity bursts are available.</p> : <div className="grid gap-4 lg:grid-cols-2">
              {activityBursts.map((b) => (
                <article key={b.id} className="card card-pad">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <h3 className="text-sm font-semibold text-white">
                      Burst window · {formatDateTime(b.start)}
                    </h3>
                    <span className="badge bg-danger-500/15 text-danger-300 border border-danger-500/30">
                      {Math.round(b.messageCount / b.avgBaseline)}× baseline
                    </span>
                  </div>
                  <div className="mt-3 grid grid-cols-3 gap-2 text-center">
                    <div className="rounded-xl border border-navy-700 bg-navy-850/70 p-2">
                      <p className="font-display text-xl font-semibold text-white">{b.messageCount}</p>
                      <p className="text-[11px] text-slate-500">messages</p>
                    </div>
                    <div className="rounded-xl border border-navy-700 bg-navy-850/70 p-2">
                      <p className="font-display text-xl font-semibold text-white">{b.avgBaseline}/hr</p>
                      <p className="text-[11px] text-slate-500">baseline</p>
                    </div>
                    <div className="rounded-xl border border-navy-700 bg-navy-850/70 p-2">
                      <p className="truncate text-sm font-semibold text-slate-200">{b.dominantSender.replace('Participant ', 'P')}</p>
                      <p className="text-[11px] text-slate-500">most active</p>
                    </div>
                  </div>
                  <p className="mt-3 text-sm leading-relaxed text-slate-300">{b.description}</p>
                  <Expandable id={`burst-${b.id}`}>
                    <p className="rounded-xl border border-navy-700 bg-navy-900 p-3 text-xs leading-relaxed text-slate-400">
                      Window: {formatDateTime(b.start)} → {formatDateTime(b.end)}. A burst is a statistical outlier in
                      message volume; it is an investigative indicator and does not by itself imply coordination.
                    </p>
                  </Expandable>
                </article>
              ))}
            </div>}
          </section>
        )}

        {/* E. Shared URLs */}
        {show.urls && (
          <section aria-labelledby="cs-urls">
            <h2 id="cs-urls" className="mb-3 flex items-center gap-2 text-lg font-semibold">
              <Link2 className="h-5 w-5 text-accent-300" /> Shared URLs
            </h2>
            {sharedUrls.length === 0 ? <p className="card card-pad text-sm text-slate-400">No shared URL records are available.</p> : <div className="card overflow-hidden">
              <div className="overflow-x-auto">
                <table className="w-full min-w-[600px] text-left text-sm">
                <thead>
                  <tr className="border-b border-navy-700/70 text-xs uppercase tracking-wider text-slate-500">
                    <th scope="col" className="px-4 py-3 font-medium">URL</th>
                    <th scope="col" className="px-4 py-3 font-medium">Appearances</th>
                    <th scope="col" className="hidden px-4 py-3 font-medium sm:table-cell">Senders</th>
                    <th scope="col" className="hidden px-4 py-3 font-medium md:table-cell">Note</th>
                    <th scope="col" className="px-4 py-3 font-medium">Indicator</th>
                  </tr>
                </thead>
                <tbody>
                  {sharedUrls.map((u) => (
                    <tr key={u.id} className="border-b border-navy-800 last:border-0 hover:bg-navy-850/50">
                      <td className="px-4 py-3">
                        <span className="flex items-center gap-2 font-mono text-xs text-accent-300">
                          <Copy className="h-3 w-3 shrink-0 text-slate-500" /> {u.url}
                        </span>
                        <span className="mt-1 block text-[11px] text-slate-500">First seen {formatDateTime(u.firstSeen)}</span>
                      </td>
                      <td className="px-4 py-3 font-semibold text-white">{u.appearances}</td>
                      <td className="hidden px-4 py-3 text-xs text-slate-300 sm:table-cell">{u.senders.join(', ')}</td>
                      <td className="hidden max-w-xs px-4 py-3 text-xs leading-relaxed text-slate-400 md:table-cell">{u.note}</td>
                      <td className="px-4 py-3">
                        <span className={`badge ${riskStyles[u.indicator === 'high' ? 'high' : u.indicator === 'medium' ? 'medium' : 'low']}`}>
                          {u.indicator === 'high' ? 'Elevated' : u.indicator === 'medium' ? 'Some' : 'Few'}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
                </table>
              </div>
            </div>}
          </section>
        )}

        {/* Disclaimer */}
        <section className="card flex items-start gap-3 p-5" aria-label="Interpretation note">
          <MessageSquare className="mt-0.5 h-5 w-5 shrink-0 text-slate-400" />
          <p className="text-xs leading-relaxed text-slate-400">
            {backendResult
              ? 'These signal records come from the selected backend investigation. Repetition or synchronised posting is an investigative indicator, not proof of shared identity or intent.'
              : investigation
                ? demoInvestigation?.source === 'synthetic-demo'
                  ? 'These are synthetic demonstration findings, not verified analysis. Similar wording or synchronised posting does not prove shared identity or intent, and nothing here labels any participant a scammer or the group fraudulent.'
                  : 'These signal records come from the selected backend investigation. Similar wording or synchronised posting does not prove shared identity or intent, and nothing here labels any participant a scammer or the group fraudulent.'
                : 'No investigation is selected. No signal findings are displayed.'}
          </p>
        </section>
      </div>}
    </div>
  );
}
