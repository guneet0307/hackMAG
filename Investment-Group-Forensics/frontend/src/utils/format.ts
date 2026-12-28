export function formatDateTime(iso: string): string {
  const d = new Date(iso);
  return d.toLocaleString('en-GB', {
    day: '2-digit',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
    timeZone: 'UTC',
  });
}

export function formatTime(iso: string): string {
  const d = new Date(iso);
  return d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', hour12: false, timeZone: 'UTC' });
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function isValidUrl(value: string): boolean {
  try {
    const u = new URL(value);
    return u.protocol === 'http:' || u.protocol === 'https:';
  } catch {
    return false;
  }
}

export const riskStyles: Record<'low' | 'medium' | 'high' | 'critical', string> = {
  low: 'bg-success-500/15 text-success-400 border border-success-500/30',
  medium: 'bg-warning-400/15 text-warning-400 border border-warning-400/30',
  high: 'bg-danger-500/15 text-danger-300 border border-danger-500/30',
  critical: 'bg-red-950/40 text-red-200 border border-red-500/50',
};

export const riskLabel: Record<'low' | 'medium' | 'high' | 'critical', string> = {
  low: 'Few indicators',
  medium: 'Some indicators',
  high: 'Elevated indicators',
  critical: 'Critical indicators',
};
