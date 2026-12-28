import {
  Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts';

const axisStyle = { fill: '#94a3b8', fontSize: 11 };
const gridStroke = '#1a2a4f';
const tooltipStyle = {
  backgroundColor: '#0d1730',
  border: '1px solid #24375f',
  borderRadius: 12,
  color: '#e2e8f0',
  fontSize: 12,
};

function formatTimestampTick(value: number, includeYear: boolean): string {
  const date = new Date(value);
  const parts = new Intl.DateTimeFormat('en-GB', {
    day: '2-digit',
    month: 'short',
    ...(includeYear ? { year: '2-digit' as const } : {}),
    hour: '2-digit',
    hourCycle: 'h23',
    timeZone: 'UTC',
  }).formatToParts(date);
  const part = (type: Intl.DateTimeFormatPartTypes) => parts.find((item) => item.type === type)?.value ?? '';
  return `${part('day')} ${part('month')}${includeYear ? ` ${part('year')}` : ''} ${part('hour')}h`;
}

function formatTimestampTooltip(value: number): string {
  return new Intl.DateTimeFormat('en-GB', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
    timeZone: 'UTC',
    timeZoneName: 'short',
  }).format(new Date(value));
}

function needsYear(timestamps: number[]): boolean {
  return new Set(timestamps.map((timestamp) => new Date(timestamp).getUTCFullYear())).size > 1;
}

export function ActivityChart({ data }: { data: { timestamp: number; hour: string; count: number }[] }) {
  const burstColor = (count: number) => (count >= 15 ? '#ef4444' : count >= 8 ? '#f59e0b' : '#6366f1');
  const includeYear = needsYear(data.map((point) => point.timestamp));
  return (
    <ResponsiveContainer width="100%" height={260}>
      <BarChart data={data} margin={{ top: 8, right: 16, left: 8, bottom: 0 }}>
        <CartesianGrid stroke={gridStroke} strokeDasharray="3 3" vertical={false} />
        <XAxis
          type="number"
          dataKey="timestamp"
          scale="time"
          domain={['dataMin', 'dataMax']}
          tick={axisStyle}
          tickFormatter={(value: number) => formatTimestampTick(value, includeYear)}
          tickLine={false}
          axisLine={{ stroke: gridStroke }}
          tickCount={5}
          minTickGap={24}
          padding={{ left: 8, right: 8 }}
        />
        <YAxis tick={axisStyle} tickLine={false} axisLine={false} allowDecimals={false} width={48} />
        <Tooltip contentStyle={tooltipStyle} cursor={{ fill: '#6366f122' }} labelFormatter={(value) => formatTimestampTooltip(Number(value))} />
        <Bar dataKey="count" name="Messages" radius={[4, 4, 0, 0]}>
          {data.map((d, i) => (
            <Cell key={i} fill={burstColor(d.count)} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

export function RiskChart({ data }: { data: { category: string; value: number }[] }) {
  return (
    <ResponsiveContainer width="100%" height={260}>
      <BarChart data={data} layout="vertical" margin={{ top: 8, right: 16, left: 40, bottom: 0 }}>
        <CartesianGrid stroke={gridStroke} strokeDasharray="3 3" horizontal={false} />
        <XAxis type="number" tick={axisStyle} tickLine={false} axisLine={false} allowDecimals={false} />
        <YAxis type="category" dataKey="category" tick={axisStyle} tickLine={false} axisLine={false} width={130} />
        <Tooltip contentStyle={tooltipStyle} cursor={{ fill: '#6366f122' }} />
        <Bar dataKey="value" name="Messages flagged" fill="#818cf8" radius={[0, 4, 4, 0]} barSize={14} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function DistributionChart({ data }: { data: { sender: string; normal: number; promotional: number }[] }) {
  return (
    <ResponsiveContainer width="100%" height={300}>
      <BarChart data={data} margin={{ top: 8, right: 8, left: -18, bottom: 18 }}>
        <CartesianGrid stroke={gridStroke} strokeDasharray="3 3" vertical={false} />
        <XAxis dataKey="sender" tick={axisStyle} tickLine={false} axisLine={{ stroke: gridStroke }} interval={0} />
        <YAxis tick={axisStyle} tickLine={false} axisLine={false} allowDecimals={false} />
        <Tooltip contentStyle={tooltipStyle} cursor={{ fill: '#6366f122' }} />
        <Legend wrapperStyle={{ fontSize: 11, color: '#94a3b8' }} />
        <Bar dataKey="normal" name="Normal" stackId="messages" fill="#38bdf8" radius={[0, 0, 0, 0]} />
        <Bar dataKey="promotional" name="Promotional" stackId="messages" fill="#ef4444" radius={[4, 4, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function PromoOverTimeChart({ data }: { data: { timestamp: number; hour: string; promo: number; total: number }[] }) {
  const includeYear = needsYear(data.map((point) => point.timestamp));
  return (
    <ResponsiveContainer width="100%" height={260}>
      <LineChart data={data} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
        <CartesianGrid stroke={gridStroke} strokeDasharray="3 3" vertical={false} />
        <XAxis
          type="number"
          dataKey="timestamp"
          scale="time"
          domain={['dataMin', 'dataMax']}
          tick={axisStyle}
          tickFormatter={(value: number) => formatTimestampTick(value, includeYear)}
          tickLine={false}
          axisLine={{ stroke: gridStroke }}
          tickCount={5}
          minTickGap={24}
          padding={{ left: 8, right: 8 }}
        />
        <YAxis tick={axisStyle} tickLine={false} axisLine={false} allowDecimals={false} />
        <Tooltip contentStyle={tooltipStyle} labelFormatter={(value) => formatTimestampTooltip(Number(value))} />
        <Legend wrapperStyle={{ fontSize: 11, color: '#94a3b8' }} />
        <Line type="monotone" dataKey="total" name="All messages" stroke="#38bdf8" strokeWidth={2} dot={{ r: 3, fill: '#38bdf8' }} />
        <Line type="monotone" dataKey="promo" name="Promotional" stroke="#ef4444" strokeWidth={2} dot={{ r: 3, fill: '#ef4444' }} />
      </LineChart>
    </ResponsiveContainer>
  );
}
