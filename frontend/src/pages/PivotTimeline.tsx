import { useMemo, useState } from 'react';
import {
  CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis, Bar, BarChart, Cell,
} from 'recharts';
import { CalendarDays, ChevronDown, Zap } from 'lucide-react';
import PageHeader from '@/components/navigation/PageHeader';
import EmptyState from '@/components/common/EmptyState';
import { useInvestigation } from '@/context/InvestigationState';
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
  all: 'All categories',
  burst: 'Activity bursts',
  promo: 'Promotional messages',
  claim: 'Recurring claims',
  url: 'URL appearances',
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
  const [selectedDate, setSelectedDate] = useState<string>('all');
  const [category, setCategory] = useState<CategoryFilter>('all');

  const selectedResult = investigation;
  const messages = selectedResult?.messages;
  const claims = selectedResult?.claims;
  const urls = selectedResult?.urls;
  const bursts = selectedResult?.bursts ?? EMPTY_BURSTS;
  const hasMessageArray = Boolean(selectedResult && Array.isArray(selectedResult.messages));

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
    return Array.from(dates).sort();
  }, [messages, bursts, urls]);

  const activityForDate = useMemo(() => selectedDate === 'all'
    ? messagePoints
    : messagePoints.filter((point) => new Date(point.timestamp).toISOString().slice(0, 10) === selectedDate), [messagePoints, selectedDate]);
  const fiveMinutesForDate = useMemo(() => selectedDate === 'all'
    ? fiveMinutePoints
    : fiveMinutePoints.filter((point) => new Date(point.timestamp).toISOString().slice(0, 10) === selectedDate), [fiveMinutePoints, selectedDate]);

  const events = useMemo<TimelineItem[]>(() => {
    if (!investigation) return [];
    if ('source' in investigation && investigation.source === 'synthetic-demo') {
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
  }, [bursts, investigation, messages, urls]);

  const filteredEvents = useMemo(() => events
    .filter((event) => selectedDate === 'all' || dateKey(event.timestamp) === selectedDate)
    .filter((event) => category === 'all' || event.type === category)
    .sort((a, b) => (parseTimestamp(a.timestamp) ?? 0) - (parseTimestamp(b.timestamp) ?? 0)), [category, events, selectedDate]);

  const urlCounts = useMemo(() => urls?.map((url) => ({ url: url.url, appearances: url.appearances })) ?? null, [urls]);
  const claimCounts = useMemo(() => claims?.map((claim) => ({ claim: claim.claim, occurrences: claim.occurrences })) ?? null, [claims]);
  const filteredUrlCounts = useMemo(() => urlCounts?.filter((url) => {
    if (selectedDate === 'all') return true;
    const selectedUrls = urls?.filter((item) => item.url === url.url) ?? [];
    return selectedUrls.some((item) => dateKey(item.firstSeen) === selectedDate);
  }) ?? null, [selectedDate, urlCounts, urls]);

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

  const demoMode = Boolean('source' in investigation && investigation.source === 'synthetic-demo');
  const subtitle = demoMode
    ? 'Synthetic demonstration timeline. Date filters select calendar days; category filters apply to timestamped timeline events, not the message activity charts.'
    : 'Timeline derived from the selected result only. Date filters select available UTC calendar dates; category filters apply to timestamped events, not message activity charts.';

  return (
    <div className="mx-auto max-w-7xl">
      <PageHeader
        title="Pivot Timeline"
        subtitle={subtitle}
        breadcrumbs={[{ label: 'Dashboard', to: '/dashboard' }, { label: 'Pivot Timeline' }]}
        actions={<span className={getProvenanceBadgeClass(investigation)}>{getProvenanceLabel(investigation)}</span>}
      />

      <div className="card card-pad mb-6 flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Date filter">
          <CalendarDays className="h-4 w-4 text-slate-500" />
          <button onClick={() => setSelectedDate('all')} className={`chip ${selectedDate === 'all' ? 'chip-active' : ''}`} aria-pressed={selectedDate === 'all'}>All dates</button>
          {dateOptions.map((date) => <button key={date} onClick={() => setSelectedDate(date)} className={`chip ${selectedDate === date ? 'chip-active' : ''}`} aria-pressed={selectedDate === date}>{date}</button>)}
          {dateOptions.length === 0 && <span className="text-xs text-slate-500">No valid timestamps available for date filtering.</span>}
        </div>
        <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Timeline event category filter">
          {(Object.keys(CATEGORY_LABEL) as CategoryFilter[]).map((item) => (
            <button key={item} onClick={() => setCategory(item)} className={`chip ${category === item ? 'chip-active' : ''}`} aria-pressed={category === item}>{CATEGORY_LABEL[item]}</button>
          ))}
          <span className="basis-full text-xs text-slate-500">Category filters affect the timestamped event list only.</span>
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
          <p className="mb-3 text-xs text-slate-500">Claim occurrence totals are not date-filtered because claim timestamps are not available.</p>
          {claimCounts?.length ? <ResponsiveContainer width="100%" height={200}>
            <BarChart data={claimCounts} layout="vertical" margin={{ top: 8, right: 16, left: 30, bottom: 0 }}>
              <CartesianGrid stroke="#1a2a4f" strokeDasharray="3 3" horizontal={false} />
              <XAxis type="number" tick={{ fill: '#94a3b8', fontSize: 10 }} tickLine={false} axisLine={false} allowDecimals={false} />
              <YAxis type="category" dataKey="claim" tick={{ fill: '#94a3b8', fontSize: 10 }} tickLine={false} axisLine={false} width={160} />
              <Tooltip contentStyle={tooltipStyle} cursor={{ fill: '#6366f122' }} />
              <Bar dataKey="occurrences" name="Occurrences" fill="#f59e0b" radius={[0, 4, 4, 0]} barSize={12} />
            </BarChart>
          </ResponsiveContainer> : <MetricUnavailable message={claims ? 'No recurring claim records are available.' : 'Unavailable: claim records were not included in this result.'} />}
        </div>
      </div>

      <section className="mt-8" aria-labelledby="tl-events">
        <h2 id="tl-events" className="mb-3 flex items-center gap-2 text-lg font-semibold">
          <Zap className="h-5 w-5 text-warning-400" /> Timestamped timeline events
          <span className="text-sm font-normal text-slate-500">({filteredEvents.length} shown)</span>
        </h2>
        {filteredEvents.length === 0 ? (
          <MetricUnavailable message={isBackendAnalysisResponse(investigation)
            ? 'Unavailable: the backend response does not include message-level, burst, or URL timestamp records needed to build timeline events.'
            : 'No timestamped message, burst, or URL events match the current date and category filters. Claims without timestamps remain in the claims chart only.'} />
        ) : (
          <div className="relative space-y-4 before:absolute before:bottom-2 before:left-[7px] before:top-2 before:w-px before:bg-navy-600 sm:before:left-1/2">
            {filteredEvents.map((event, index) => {
              const eventDate = dateKey(event.timestamp);
              const dayNumber = eventDate ? Number(eventDate.slice(-2)) : index;
              return (
                <div key={event.id} className="relative sm:pl-0">
                  <span className="absolute left-0 top-6 z-10 h-3.5 w-3.5 rounded-full border-2 border-navy-950 bg-primary-400 sm:left-1/2 sm:-ml-[7px]" aria-hidden="true" />
                  <div className={dayNumber % 2 === 0 ? 'sm:pl-[calc(50%+24px)]' : 'sm:pr-[calc(50%+24px)]'}>
                    <EventCard event={event} />
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
