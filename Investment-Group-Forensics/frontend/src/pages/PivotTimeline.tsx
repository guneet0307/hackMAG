import { useMemo, useState } from 'react';
import {
  CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis, Bar, BarChart, Cell,
} from 'recharts';
import { CalendarDays, ChevronDown, Zap } from 'lucide-react';
import PageHeader from '@/components/navigation/PageHeader';
import EmptyState from '@/components/common/EmptyState';
import { useInvestigation } from '@/context/InvestigationContext';
import { formatDateTime } from '@/utils/format';
import { isBackendAnalysisResponse, type ActivityBurst, type ChatMessage, type SharedUrl, type TimelineEvent } from '@/types/investigation';
import { timelineEvents as demoTimelineEvents } from '@/data/mockData';
import { getProvenanceBadgeClass, getProvenanceLabel } from '@/utils/provenance';

type CategoryFilter = 'all' | 'burst' | 'promo' | 'claim' | 'url';
type TimelineItem = {
  id: string;
  timestamp: string;
  type: Exclude<CategoryFilter, 'all'>;
  title: string;
  description: string;
  severity?: TimelineEvent['severity'];
  detail?: string;
};
type ActivityPoint = { timestamp: number; label: string; count: number; burst: boolean };

const EMPTY_BURSTS: ActivityBurst[] = [];

const CATEGORY_LABEL: Record<CategoryFilter, string> = {
  all: 'All Categories',
  burst: 'Activity Bursts',
  promo: 'Promotional Messages',
  claim: 'Recurring Claims',
  url: 'URL Appearances',
};

const TYPE_STYLES: Record<Exclude<CategoryFilter, 'all'>, { color: string; label: string }> = {
  burst: { color: 'bg-danger-500/15 text-danger-300 border-danger-500/30', label: 'Burst' },
  promo: { color: 'bg-primary-600/20 text-primary-300 border-primary-500/30', label: 'Promotional' },
  claim: { color: 'bg-warning-400/15 text-warning-400 border-warning-400/30', label: 'Claim' },
  url: { color: 'bg-success-500/15 text-success-400 border-success-500/30', label: 'URL' },
};

function parseTimestamp(timestamp: string): number | null {
  const parsed = new Date(timestamp).getTime();
  return Number.isFinite(parsed) ? parsed : null;
}

function bucketLabel(timestamp: number, unit: 'minute' | 'fiveMinutes'): string {
  const date = new Date(timestamp);
  const dateLabel = date.toISOString().slice(0, 10);
  const minute = unit === 'fiveMinutes' ? Math.floor(date.getUTCMinutes() / 5) * 5 : date.getUTCMinutes();
  return `${dateLabel} ${String(date.getUTCHours()).padStart(2, '0')}:${String(minute).padStart(2, '0')}`;
}

function buildActivitySeries(timestamps: string[], bursts: ActivityBurst[], unit: 'minute' | 'fiveMinutes'): ActivityPoint[] {
  const bucketSize = unit === 'minute' ? 60_000 : 5 * 60_000;
  const counts = new Map<number, number>();

  timestamps.forEach((timestamp) => {
    const parsed = parseTimestamp(timestamp);
    if (parsed === null) return;
    const bucket = Math.floor(parsed / bucketSize) * bucketSize;
    counts.set(bucket, (counts.get(bucket) ?? 0) + 1);
  });

  const validBurstWindows = bursts.flatMap((burst) => {
    const start = parseTimestamp(burst.start);
    const end = parseTimestamp(burst.end);
    return start !== null && end !== null && end >= start ? [{ start, end }] : [];
  });

  return Array.from(counts.entries())
    .sort(([a], [b]) => a - b)
    .map(([timestamp, count]) => ({
      timestamp,
      label: bucketLabel(timestamp, unit),
      count,
      burst: validBurstWindows.some((window) => timestamp <= window.end && timestamp + bucketSize > window.start),
    }));
}

function EventCard({ event }: { event: TimelineItem }) {
  const [open, setOpen] = useState(false);
  const style = TYPE_STYLES[event.type];
  const parsedTimestamp = parseTimestamp(event.timestamp);

  return (
    <article className="card card-pad">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <span className={`badge ${style.color}`}>{style.label}</span>
          <h3 className="mt-2 text-sm font-semibold text-white">{event.title}</h3>
        </div>
        <div className="text-right">
          <p className="flex items-center gap-1.5 text-xs text-slate-400">
            <CalendarDays className="h-3.5 w-3.5" /> {formatDateTime(event.timestamp)}
          </p>
          {event.severity && <span className={`mt-1 inline-block text-[11px] font-semibold ${event.severity === 'high' ? 'text-danger-300' : event.severity === 'medium' ? 'text-warning-400' : 'text-success-400'}`}>
            {event.severity} severity
          </span>}
        </div>
      </div>
      <p className="mt-2 text-sm leading-relaxed text-slate-300">{event.description}</p>
      <button
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="mt-3 inline-flex items-center gap-1.5 text-xs font-semibold text-primary-300 transition-colors hover:text-primary-200"
      >
        <ChevronDown className={`h-4 w-4 transition-transform ${open ? 'rotate-180' : ''}`} />
        {open ? 'Hide details' : 'Event details'}
      </button>
      {open && (
        <div className="mt-3 animate-fade-up rounded-xl border border-navy-700 bg-navy-900 p-3">
          {event.detail && <p className="text-xs leading-relaxed text-slate-400">{event.detail}</p>}
          {parsedTimestamp !== null && <p className="mt-2 text-xs leading-relaxed text-slate-400">
            Timestamp: <span className="font-mono text-slate-300">{event.timestamp}</span>
          </p>}
          <p className="mt-2 text-xs leading-relaxed text-slate-400">Timeline records are indicators only and do not establish intent or identity.</p>
        </div>
      )}
    </article>
  );
}

function MetricUnavailable({ message }: { message: string }) {
  return <p className="flex min-h-[200px] items-center justify-center rounded-xl border border-dashed border-navy-700 px-5 text-center text-sm text-slate-400">{message}</p>;
}

function dateKey(timestamp: string): string | null {
  const parsed = parseTimestamp(timestamp);
  return parsed === null ? null : new Date(parsed).toISOString().slice(0, 10);
}

function timestampInRange(timestamp: string, startDate: string, endDate: string): boolean {
  const key = dateKey(timestamp);
  if (!key) return false;
  if (startDate && key < startDate) return false;
  if (endDate && key > endDate) return false;
  return true;
}

function burstToItem(burst: ActivityBurst, index: number): TimelineItem | null {
  const start = parseTimestamp(burst.start);
  const end = parseTimestamp(burst.end);
  if (start === null || end === null || end < start) return null;
  return {
    id: `burst-${index}-${burst.start}`,
    timestamp: burst.start,
    type: 'burst',
    title: 'Activity burst',
    description: burst.description,
    detail: `Burst window: ${burst.start} to ${burst.end}; ${burst.messageCount} messages against a baseline of ${burst.avgBaseline}.`,
  };
}

function urlToItem(url: SharedUrl): TimelineItem | null {
  if (!url.firstSeen || parseTimestamp(url.firstSeen) === null) return null;
  return {
    id: `url-${url.id}`,
    timestamp: url.firstSeen,
    type: 'url',
    title: 'URL first recorded',
    description: url.url,
    detail: `${url.appearances} appearances. ${url.note}`,
  };
}

function messageToItem(message: ChatMessage): TimelineItem | null {
  if (parseTimestamp(message.timestamp) === null) return null;
  if (message.category !== 'promotional' && message.category !== 'claim') return null;
  const type = message.category === 'promotional' ? 'promo' : 'claim';
  return {
    id: `message-${message.id}`,
    timestamp: message.timestamp,
    type,
    title: type === 'promo' ? 'Promotional message' : 'Claim-category message',
    description: message.content,
    detail: `Sender: ${message.sender}${message.flags.length ? `; flags: ${message.flags.join(', ')}` : ''}`,
  };
}

export default function PivotTimeline() {
  const { investigation } = useInvestigation();
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [selectedCategories, setSelectedCategories] = useState<Set<Exclude<CategoryFilter, 'all'>> | null>(null);

  const demoResult = investigation && !isBackendAnalysisResponse(investigation) ? investigation : null;
  const normalized = investigation && isBackendAnalysisResponse(investigation) ? investigation.normalized : undefined;
  const messages = demoResult?.messages ?? normalized?.messages;
  const claims = demoResult?.claims ?? normalized?.claims;
  const urls = demoResult?.urls ?? normalized?.urls;
  const bursts = demoResult?.bursts ?? normalized?.bursts ?? EMPTY_BURSTS;
  const hasMessageArray = Boolean(messages && Array.isArray(messages));

  const messagePoints = useMemo(() => buildActivitySeries(messages?.map((message) => message.timestamp) ?? [], bursts, 'minute'), [messages, bursts]);
  const fiveMinutePoints = useMemo(() => buildActivitySeries(messages?.map((message) => message.timestamp) ?? [], bursts, 'fiveMinutes'), [messages, bursts]);

  const dateOptions = useMemo(() => {
    const dates = new Set<string>();
    messages?.forEach((message) => {
      const key = dateKey(message.timestamp);
      if (key) dates.add(key);
    });
    bursts.forEach((burst) => {
      const key = dateKey(burst.start);
      if (key) dates.add(key);
    });
    urls?.forEach((url) => {
      const key = dateKey(url.firstSeen);
      if (key) dates.add(key);
    });
    claims?.forEach((claim) => {
      claim.timestamps?.forEach((timestamp) => {
        const key = dateKey(timestamp);
        if (key) dates.add(key);
      });
    });
    return Array.from(dates).sort();
  }, [messages, bursts, urls, claims]);

  const invalidRange = Boolean(startDate && endDate && endDate < startDate);
  const activityForDate = useMemo(() => {
    if (invalidRange) return [];
    return messagePoints.filter((point) => {
      const key = new Date(point.timestamp).toISOString().slice(0, 10);
      return (!startDate || key >= startDate) && (!endDate || key <= endDate);
    });
  }, [endDate, invalidRange, messagePoints, startDate]);
  const fiveMinutesForDate = useMemo(() => {
    if (invalidRange) return [];
    return fiveMinutePoints.filter((point) => {
      const key = new Date(point.timestamp).toISOString().slice(0, 10);
      return (!startDate || key >= startDate) && (!endDate || key <= endDate);
    });
  }, [endDate, invalidRange, fiveMinutePoints, startDate]);

  const events = useMemo<TimelineItem[]>(() => {
    if (!investigation) return [];
    if (demoResult?.source === 'synthetic-demo') {
      return demoTimelineEvents.map((event) => ({
        id: event.id,
        timestamp: event.timestamp,
        type: event.type,
        title: event.title,
        description: event.description,
        severity: event.severity,
      }));
    }

    const derived: TimelineItem[] = bursts.flatMap((burst, index) => {
      const item = burstToItem(burst, index);
      return item ? [item] : [];
    });
    messages?.forEach((message) => {
      const item = messageToItem(message);
      if (item) derived.push(item);
    });
    urls?.forEach((url) => {
      const item = urlToItem(url);
      if (item) derived.push(item);
    });
    return derived;
  }, [bursts, demoResult, investigation, messages, urls]);

  const filteredEvents = useMemo(() => {
    if (invalidRange) return [];
    return events
      .filter((event) => timestampInRange(event.timestamp, startDate, endDate))
      .filter((event) => selectedCategories === null || selectedCategories.has(event.type))
      .sort((a, b) => (parseTimestamp(a.timestamp) ?? 0) - (parseTimestamp(b.timestamp) ?? 0));
  }, [endDate, events, invalidRange, selectedCategories, startDate]);

  const urlCounts = useMemo(() => urls?.map((url) => ({ url: url.url, appearances: url.appearances })) ?? null, [urls]);
  const claimCounts = useMemo(() => {
    if (!claims) return null;
    const counts = new Map<string, number>();
    const inSelectedRange = (timestamp?: string) => {
      if (!timestamp) return !startDate && !endDate;
      return timestampInRange(timestamp, startDate, endDate);
    };

    claims.forEach((claim) => {
      if (claim.claimOccurrences?.length) {
        claim.claimOccurrences.forEach((occurrence) => {
          if (!inSelectedRange(occurrence.timestamp)) return;
          new Set(occurrence.categories
            .flatMap((category) => category.split(','))
            .map((category) => category.trim())
            .filter(Boolean))
            .forEach((category) => counts.set(category, (counts.get(category) ?? 0) + 1));
        });
        return;
      }

      if (!demoResult) return;
      if (!startDate && !endDate) {
        const categories = Array.from(new Set(
          claim.claim
            .split(',')
            .map((category) => category.trim())
            .filter(Boolean),
        ));
        categories.forEach((category) => counts.set(category, (counts.get(category) ?? 0) + claim.occurrences));
      }
    });

    return Array.from(counts.entries())
      .map(([claim, occurrences]) => ({ claim, occurrences }))
      .sort((a, b) => b.occurrences - a.occurrences || a.claim.localeCompare(b.claim));
  }, [claims, demoResult, endDate, startDate]);
  const filteredUrlCounts = useMemo(() => urlCounts?.filter((url) => {
    if (!startDate && !endDate) return true;
    const selectedUrls = urls?.filter((item) => item.url === url.url) ?? [];
    return selectedUrls.some((item) => timestampInRange(item.firstSeen, startDate, endDate));
  }) ?? null, [endDate, startDate, urlCounts, urls]);

  const tooltipStyle = {
    backgroundColor: '#0d1730',
    border: '1px solid #24375f',
    borderRadius: 12,
    color: '#e2e8f0',
    fontSize: 12,
  };

  if (!investigation) {
    return <div className="mx-auto max-w-7xl">
      <PageHeader title="Pivot Timeline" subtitle="Explore message activity and timestamped signal records from a selected investigation." breadcrumbs={[{ label: 'Dashboard', to: '/dashboard' }, { label: 'Pivot Timeline' }]} />
      <EmptyState title="No investigation selected" description="Run a chat-file analysis to build a timeline from its available messages and signals." />
    </div>;
  }

  const demoMode = Boolean(demoResult?.source === 'synthetic-demo');
  const subtitle = demoMode
    ? 'Synthetic demonstration timeline.'
    : 'Review timestamped findings for the selected investigation.';

  return (
    <div className="mx-auto max-w-7xl">
      <PageHeader
        title="Pivot Timeline"
        subtitle={subtitle}
        breadcrumbs={[{ label: 'Dashboard', to: '/dashboard' }, { label: 'Pivot Timeline' }]}
        actions={<span className={getProvenanceBadgeClass(investigation)}>{getProvenanceLabel(investigation)}</span>}
      />

      <div className="card card-pad mb-6 space-y-5">
        <div>
          <div className="mb-3 flex items-center gap-2">
            <CalendarDays className="h-4 w-4 text-slate-500" />
            <h2 className="text-sm font-semibold text-white">Date range</h2>
          </div>
          <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
            <label className="text-xs text-slate-400">Start date
              <input type="date" value={startDate} min={dateOptions[0] || undefined} max={dateOptions[dateOptions.length - 1] || undefined}
                onChange={(event) => setStartDate(event.target.value)}
                className="mt-1 block rounded-lg border border-navy-700 bg-navy-850 px-3 py-2 text-sm text-slate-200" />
            </label>
            <label className="text-xs text-slate-400">End date
              <input type="date" value={endDate} min={dateOptions[0] || undefined} max={dateOptions[dateOptions.length - 1] || undefined}
                onChange={(event) => setEndDate(event.target.value)}
                className="mt-1 block rounded-lg border border-navy-700 bg-navy-850 px-3 py-2 text-sm text-slate-200" />
            </label>
            <button onClick={() => { setStartDate(''); setEndDate(''); }} className="btn-ghost">All dates</button>
          </div>
          {invalidRange ? (
            <p className="mt-2 text-xs text-danger-300">End date must be on or after the start date.</p>
          ) : (
            <p className="mt-2 text-xs text-slate-500">
              Selected range: {startDate || dateOptions[0] || 'first available date'} to {endDate || dateOptions[dateOptions.length - 1] || 'last available date'}
            </p>
          )}
        </div>
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <div className="card card-pad">
          <h2 className="text-base font-semibold">Messages per minute</h2>
          <p className="mb-3 text-xs text-slate-500">Each point is a UTC calendar date and minute. Known burst intervals are highlighted.</p>
          {hasMessageArray && activityForDate.length > 0 ? <ResponsiveContainer width="100%" height={220}>
            <LineChart data={activityForDate} margin={{ top: 8, right: 8, left: -22, bottom: 0 }}>
              <CartesianGrid stroke="#1a2a4f" strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="label" tick={{ fill: '#94a3b8', fontSize: 10 }} tickLine={false} interval="preserveStartEnd" />
              <YAxis tick={{ fill: '#94a3b8', fontSize: 10 }} tickLine={false} axisLine={false} allowDecimals={false} />
              <Tooltip contentStyle={tooltipStyle} labelFormatter={(_, payload) => payload?.[0]?.payload?.label ?? ''} />
              <Line type="monotone" dataKey="count" name="Messages/min" stroke="#38bdf8" strokeWidth={2} dot={false} />
            </LineChart>
          </ResponsiveContainer> : <MetricUnavailable message={!hasMessageArray ? 'Unavailable: message-level records were not included in this result.' : 'No messages have valid timestamps for this date selection.'} />}
        </div>

        <div className="card card-pad">
          <h2 className="text-base font-semibold">Messages per five-minute interval</h2>
          <p className="mb-3 text-xs text-slate-500">Buckets retain their UTC date; known burst intervals are highlighted.</p>
          {hasMessageArray && fiveMinutesForDate.length > 0 ? <ResponsiveContainer width="100%" height={220}>
            <BarChart data={fiveMinutesForDate} margin={{ top: 8, right: 8, left: -22, bottom: 0 }}>
              <CartesianGrid stroke="#1a2a4f" strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="label" tick={{ fill: '#94a3b8', fontSize: 10 }} tickLine={false} interval="preserveStartEnd" />
              <YAxis tick={{ fill: '#94a3b8', fontSize: 10 }} tickLine={false} axisLine={false} allowDecimals={false} />
              <Tooltip contentStyle={tooltipStyle} labelFormatter={(_, payload) => payload?.[0]?.payload?.label ?? ''} />
              <Bar dataKey="count" name="Messages" radius={[3, 3, 0, 0]}>
                {fiveMinutesForDate.map((point) => <Cell key={point.timestamp} fill={point.burst ? '#ef4444' : '#6366f1'} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer> : <MetricUnavailable message={!hasMessageArray ? 'Unavailable: message-level records were not included in this result.' : 'No messages have valid timestamps for this date selection.'} />}
        </div>

        <div className="card card-pad">
          <h2 className="text-base font-semibold">Repeated URL appearances</h2>
          <p className="mb-3 text-xs text-slate-500">Date selection filters URLs by first-seen date; appearance counts are the selected result’s totals.</p>
          {filteredUrlCounts?.length ? <ResponsiveContainer width="100%" height={200}>
            <BarChart data={filteredUrlCounts} layout="vertical" margin={{ top: 8, right: 16, left: 30, bottom: 0 }}>
              <CartesianGrid stroke="#1a2a4f" strokeDasharray="3 3" horizontal={false} />
              <XAxis type="number" tick={{ fill: '#94a3b8', fontSize: 10 }} tickLine={false} axisLine={false} allowDecimals={false} />
              <YAxis type="category" dataKey="url" tick={{ fill: '#94a3b8', fontSize: 10 }} tickLine={false} axisLine={false} width={160} />
              <Tooltip contentStyle={tooltipStyle} cursor={{ fill: '#6366f122' }} />
              <Bar dataKey="appearances" name="Appearances" fill="#22c55e" radius={[0, 4, 4, 0]} barSize={12} />
            </BarChart>
          </ResponsiveContainer> : <MetricUnavailable message={urls ? 'No URL records match this date selection.' : 'Unavailable: URL records were not included in this result.'} />}
        </div>

        <div className="card card-pad">
          <h2 className="text-base font-semibold">Recurring claim occurrences</h2>
          {claimCounts?.length ? <ResponsiveContainer width="100%" height={Math.max(200, claimCounts.length * 34)}>
            <BarChart data={claimCounts} layout="vertical" margin={{ top: 8, right: 16, left: 8, bottom: 0 }}>
              <CartesianGrid stroke="#1a2a4f" strokeDasharray="3 3" horizontal={false} />
              <XAxis type="number" tick={{ fill: '#94a3b8', fontSize: 10 }} tickLine={false} axisLine={false} allowDecimals={false} />
              <YAxis type="category" dataKey="claim" tick={{ fill: '#94a3b8', fontSize: 10 }} tickLine={false} axisLine={false} width={240} />
              <Tooltip contentStyle={tooltipStyle} cursor={{ fill: '#6366f122' }} />
              <Bar dataKey="occurrences" name="Occurrences" fill="#f59e0b" radius={[0, 4, 4, 0]} barSize={12} />
            </BarChart>
          </ResponsiveContainer> : <MetricUnavailable message={claims ? 'No recurring claim records are available.' : 'Unavailable: claim records were not included in this result.'} />}
        </div>
      </div>

      <section className="card card-pad mt-6" aria-labelledby="timeline-event-filters">
        <h2 id="timeline-event-filters" className="text-sm font-semibold text-white">Timeline Event Filters</h2>
        <div className="mt-3 flex flex-wrap gap-2" role="group" aria-label="Timeline event category filters">
          <button
            onClick={() => setSelectedCategories(null)}
            className={`chip ${selectedCategories === null ? 'chip-active' : ''}`}
            aria-pressed={selectedCategories === null}
          >All Categories</button>
          {(Object.keys(CATEGORY_LABEL).filter((item) => item !== 'all') as Exclude<CategoryFilter, 'all'>[]).map((item) => (
            <button
              key={item}
              onClick={() => setSelectedCategories((current) => {
                const next = new Set(current ?? []);
                if (next.has(item)) next.delete(item);
                else next.add(item);
                return next;
              })}
              className={`chip ${selectedCategories?.has(item) ? 'chip-active' : ''}`}
              aria-pressed={selectedCategories?.has(item) ?? false}
            >{CATEGORY_LABEL[item]}</button>
          ))}
        </div>
        <button onClick={() => { setStartDate(''); setEndDate(''); setSelectedCategories(null); }} className="btn-ghost mt-4">Reset Filters</button>
      </section>

      <section className="mt-8" aria-labelledby="tl-events">
        <h2 id="tl-events" className="mb-3 flex items-center gap-2 text-lg font-semibold">
          <Zap className="h-5 w-5 text-warning-400" /> Timestamped timeline events
          <span className="text-sm font-normal text-slate-500">({filteredEvents.length} shown)</span>
        </h2>
        {invalidRange ? (
          <MetricUnavailable message="End date must be on or after the start date." />
        ) : filteredEvents.length === 0 ? (
          <MetricUnavailable message={isBackendAnalysisResponse(investigation)
            ? 'No timestamped events match the selected date range and categories.'
            : 'No timestamped message, burst, or URL events match the selected date range and categories.'} />
        ) : (
          <div className="-mx-2 overflow-x-auto px-2 pb-3 sm:mx-0 sm:px-0">
            <div className="relative min-w-max px-4">
              <div className="absolute left-4 right-4 top-[76px] h-px bg-navy-600" aria-hidden="true" />
              <ol className="flex items-start gap-4 sm:gap-5" aria-label="Chronological timeline events">
                {filteredEvents.map((event) => (
                  <li key={event.id} className="relative w-[16.5rem] shrink-0 sm:w-72">
                    <p className="mb-3 h-12 text-center text-xs leading-5 text-slate-400">
                      {formatDateTime(event.timestamp)}
                    </p>
                    <span className="absolute left-1/2 top-[70px] z-10 h-3.5 w-3.5 -translate-x-1/2 rounded-full border-2 border-navy-950 bg-primary-400" aria-hidden="true" />
                    <div className="mt-7">
                      <EventCard event={event} />
                    </div>
                  </li>
                ))}
              </ol>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
