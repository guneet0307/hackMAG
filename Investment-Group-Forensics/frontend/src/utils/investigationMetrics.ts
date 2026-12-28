import { isBackendAnalysisResponse, type Finding, type InvestigationResult } from '@/types/investigation';

export interface CategoryCount {
  label: string;
  count: number;
}

export interface RiskDistributionCount {
  label: 'Critical' | 'High' | 'Medium' | 'Low';
  range: string;
  count: number;
  color: string;
}

export interface MessageDistributionPoint {
  sender: string;
  normal: number;
  promotional: number;
}

export interface MessageActivityPoint {
  timestamp: number;
  hour: string;
  count: number;
}

export interface PromotionalActivityPoint {
  timestamp: number;
  hour: string;
  promo: number;
  total: number;
}

export interface InvestigationMetrics {
  totalMessages: number | null;
  similarPromotionalMessages: number | null;
  activityBursts: number | null;
  recurringClaims: number | null;
  urlIndicators: number | null;
  messageDistribution: MessageDistributionPoint[] | null;
  messageActivity: MessageActivityPoint[] | null;
  promotionalActivity: PromotionalActivityPoint[] | null;
  categoryCounts: CategoryCount[];
  recentFindings: Finding[];
  riskDistribution: RiskDistributionCount[];
  hasData: boolean;
}

function asRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === 'object' ? value as Record<string, unknown> : {};
}

function asArray(value: unknown): unknown[] {
  return Array.isArray(value) ? value : [];
}

function text(value: unknown, fallback = ''): string {
  return typeof value === 'string' ? value : fallback;
}

function numberText(value: unknown, fallback = 'Unknown'): string {
  return typeof value === 'number' && Number.isFinite(value) ? String(value) : fallback;
}

function normalizeEvidenceTimestamp(value: unknown): string {
  if (typeof value !== 'string' || !value) return '';
  if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?$/.test(value)) {
    return `${value}Z`;
  }
  return value;
}

function deriveBackendDashboardData(result: Extract<InvestigationResult, { filename: string }>) {
  const categories = asRecord(result.categories);
  const claimEvidence = asRecord(asRecord(categories.claims).evidence);
  const similarityEvidence = asRecord(asRecord(categories.similarity).evidence);
  const burstEvidence = asRecord(asRecord(categories.bursts).evidence);
  const linkEvidence = asRecord(asRecord(categories.links).evidence);
  const claimMessages = asArray(claimEvidence.flagged_messages).map(asRecord);
  const similarityPairs = asArray(similarityEvidence.pairs).map(asRecord);
  const semanticMatches = asArray(result.semantic_analysis?.matches).map(asRecord);
  const burstWindows = asArray(burstEvidence.burst_windows);
  const suspiciousLinks = asArray(linkEvidence.suspicious_links);
  const repeatedLinks = asArray(linkEvidence.repeated_links);

  const uniqueClaimKeys = new Set<string>();
  claimMessages.forEach((claim) => uniqueClaimKeys.add(`${text(claim.sender)}:${text(claim.message)}`));

  const urgencyKeys = new Set<string>();
  claimMessages.forEach((claim) => {
    if (asArray(claim.detected_claims).map(String).includes('urgency_tactic')) {
      urgencyKeys.add(`${text(claim.sender)}:${text(claim.message)}`);
    }
  });

  const gradeRows = asArray(result.message_grades).map(asRecord);
  const socialProofKeys = new Set<string>();
  gradeRows.forEach((grade) => {
    const reasons = asArray(grade.reasons).map(String).join(' ').toLowerCase();
    const labels = asArray(grade.ml_labels).map(String).join(' ').toLowerCase();
    if (reasons.includes('social proof') || labels.includes('suspicious social proof')) {
      socialProofKeys.add(`${text(grade.sender)}:${text(grade.message)}`);
    }
  });

  const repeatedKeys = new Set<string>();
  [...similarityPairs, ...semanticMatches].forEach((pair) => {
    const first = text(pair.message_1);
    const second = text(pair.message_2);
    if (first) repeatedKeys.add(first);
    if (second) repeatedKeys.add(second);
  });

  const categoryCounts: CategoryCount[] = [
    { label: 'Suspicious investment claims', count: uniqueClaimKeys.size },
    { label: 'Urgency & pressure tactics', count: urgencyKeys.size },
    { label: 'Suspicious social proof', count: socialProofKeys.size },
    { label: 'Repeated / similar messages', count: repeatedKeys.size },
    { label: 'Coordinated activity / bursts', count: burstWindows.length },
    { label: 'Suspicious URLs / domains', count: new Set([...suspiciousLinks, ...repeatedLinks].map((item) => {
      const record = asRecord(item);
      return text(record.original_url) || text(record.url) || text(record.domain);
    }).filter(Boolean)).size },
  ];

  const findingByKey = new Map<string, Finding>();
  gradeRows.forEach((grade, position) => {
    const gradeValue = text(grade.grade).toLowerCase();
    const reasons = asArray(grade.reasons).map(String);
    if (gradeValue === 'low' || reasons.length === 0) return;
    const message = text(grade.message);
    const key = `grade:${text(grade.index, String(position))}:${message}`;
    findingByKey.set(key, {
      id: `finding-${position + 1}`,
      title: reasons[0] || 'Backend flagged message',
      category: reasons.some((reason) => reason.toLowerCase().includes('claim'))
        ? 'Investment/claim evidence'
        : 'Message grading',
      timestamp: normalizeEvidenceTimestamp(grade.timestamp),
      evidence: message,
      risk: gradeValue === 'critical' ? 'critical' : gradeValue === 'high' ? 'high' : 'medium',
      sender: text(grade.sender, 'Unknown'),
    });
  });

  claimMessages.forEach((claim, position) => {
    const message = text(claim.message);
    const key = `claim:${text(claim.sender)}:${message}`;
    if (findingByKey.has(key) || Array.from(findingByKey.values()).some((finding) => finding.evidence === message)) return;
    const severity = text(claim.risk_level).toLowerCase();
    findingByKey.set(key, {
      id: `claim-finding-${position + 1}`,
      title: asArray(claim.detected_claims).map(String).join(', ') || 'Suspicious investment claim',
      category: 'Investment claim',
      timestamp: normalizeEvidenceTimestamp(claim.timestamp),
      evidence: message,
      risk: severity === 'high' ? 'high' : severity === 'medium' ? 'medium' : 'low',
      sender: text(claim.sender, 'Unknown'),
    });
  });

  [...suspiciousLinks, ...repeatedLinks].forEach((item, position) => {
    const record = asRecord(item);
    const url = text(record.original_url) || text(record.url) || text(record.domain);
    if (!url) return;
    const key = `link:${url}`;
    if (findingByKey.has(key)) return;
    const severity = text(record.risk_level).toLowerCase();
    findingByKey.set(key, {
      id: `link-finding-${position + 1}`,
      title: 'Suspicious or repeated URL/domain',
      category: 'URL/domain',
      timestamp: normalizeEvidenceTimestamp(text(record.timestamp) || text(record.first_seen)),
      evidence: url,
      risk: severity === 'high' ? 'high' : severity === 'medium' ? 'medium' : 'low',
      sender: asArray(record.senders).map(String).join(', ') || undefined,
    });
  });

  burstWindows.forEach((item, position) => {
    const burst = asRecord(item);
    const start = text(burst.window_start) || text(burst.start);
    const key = `burst:${start}`;
    if (findingByKey.has(key)) return;
    findingByKey.set(key, {
      id: `burst-finding-${position + 1}`,
      title: 'Coordinated activity burst',
      category: 'Activity burst',
      timestamp: normalizeEvidenceTimestamp(start),
      evidence: `${numberText(burst.message_count, numberText(burst.count))} messages in burst window`,
      risk: 'high',
      sender: text(burst.dominant_sender),
    });
  });

  const recentFindings = Array.from(findingByKey.values())
    .sort((a, b) => {
      const aTime = Date.parse(a.timestamp);
      const bTime = Date.parse(b.timestamp);
      if (Number.isFinite(aTime) && Number.isFinite(bTime)) return bTime - aTime;
      if (Number.isFinite(aTime)) return -1;
      if (Number.isFinite(bTime)) return 1;
      return 0;
    });

  const grades = { Critical: 0, High: 0, Medium: 0, Low: 0 };
  gradeRows.forEach((grade) => {
    const gradeName = text(grade.grade);
    if (gradeName === 'Critical' || gradeName === 'High' || gradeName === 'Medium' || gradeName === 'Low') {
      grades[gradeName as 'Critical' | 'High' | 'Medium' | 'Low'] += 1;
    }
  });
  const riskDistribution: RiskDistributionCount[] = [
    { label: 'Critical', range: 'Backend message grade', count: grades.Critical, color: '#dc2626' },
    { label: 'High', range: 'Backend message grade', count: grades.High, color: '#f97316' },
    { label: 'Medium', range: 'Backend message grade', count: grades.Medium, color: '#eab308' },
    { label: 'Low', range: 'Backend message grade', count: grades.Low, color: '#22c55e' },
  ];

  return { categoryCounts, recentFindings, riskDistribution };
}

function formatHour(timestamp: number): string {
  const date = new Date(timestamp);
  return `${String(date.getUTCDate()).padStart(2, '0')} ${date.toLocaleString('en-GB', { month: 'short', timeZone: 'UTC' })} ${String(date.getUTCHours()).padStart(2, '0')}:00 UTC`;
}

export function deriveInvestigationMetrics(result: InvestigationResult): InvestigationMetrics {
  if (isBackendAnalysisResponse(result)) {
    const dashboardData = deriveBackendDashboardData(result);
    const normalized = result.normalized;
    if (normalized) {
      const activityByHour = new Map<number, { total: number; promo: number }>();
      const distributionBySender = new Map<string, MessageDistributionPoint>();
      normalized.messages.forEach((message) => {
        const timestamp = new Date(message.timestamp).getTime();
        if (Number.isFinite(timestamp)) {
          const hour = Math.floor(timestamp / 3_600_000) * 3_600_000;
          const activity = activityByHour.get(hour) ?? { total: 0, promo: 0 };
          activity.total += 1;
          if (message.category === 'promotional') activity.promo += 1;
          activityByHour.set(hour, activity);
        }
        const senderData = distributionBySender.get(message.sender) ?? { sender: message.sender, normal: 0, promotional: 0 };
        if (message.category === 'promotional') senderData.promotional += 1;
        else if (message.category === 'normal') senderData.normal += 1;
        distributionBySender.set(message.sender, senderData);
      });
      const sortedActivity = Array.from(activityByHour.entries()).sort(([a], [b]) => a - b);
      return {
        totalMessages: result.total_messages,
        similarPromotionalMessages: normalized.similarityGroups.length,
        activityBursts: normalized.bursts.length,
        recurringClaims: normalized.claims.length,
        urlIndicators: normalized.urls.length,
        messageDistribution: normalized.messages.length ? Array.from(distributionBySender.values()) : null,
        messageActivity: sortedActivity.length
          ? sortedActivity.map(([hour, counts]) => ({ timestamp: hour, hour: formatHour(hour), count: counts.total }))
          : null,
        promotionalActivity: sortedActivity.length
          ? sortedActivity.map(([hour, counts]) => ({ timestamp: hour, hour: formatHour(hour), promo: counts.promo, total: counts.total }))
          : null,
        ...dashboardData,
        hasData: normalized.messages.length > 0 || normalized.similarityGroups.length > 0 || normalized.claims.length > 0 || normalized.bursts.length > 0 || normalized.urls.length > 0,
      };
    }
    return {
      totalMessages: result.total_messages,
      similarPromotionalMessages: null,
      activityBursts: null,
      recurringClaims: null,
      urlIndicators: null,
      messageDistribution: null,
      messageActivity: null,
      promotionalActivity: null,
      ...dashboardData,
      hasData: true,
    };
  }

  const messages = result.messages;
  const activityByHour = new Map<number, { total: number; promo: number }>();
  const distributionBySender = new Map<string, MessageDistributionPoint>();

  messages?.forEach((message) => {
    const timestamp = new Date(message.timestamp).getTime();
    if (!Number.isFinite(timestamp)) return;

    const hour = Math.floor(timestamp / 3_600_000) * 3_600_000;
    const activity = activityByHour.get(hour) ?? { total: 0, promo: 0 };
    activity.total += 1;
    // Promotional activity includes only messages explicitly categorized as promotional.
    if (message.category === 'promotional') activity.promo += 1;
    activityByHour.set(hour, activity);

    const senderData = distributionBySender.get(message.sender) ?? {
      sender: message.sender,
      normal: 0,
      promotional: 0,
    };
    if (message.category === 'promotional') senderData.promotional += 1;
    else if (message.category === 'normal') senderData.normal += 1;
    // Claim-category messages are deliberately excluded from both chart categories.
    distributionBySender.set(message.sender, senderData);
  });

  const sortedActivity = Array.from(activityByHour.entries()).sort(([a], [b]) => a - b);

  return {
    totalMessages: messages?.length ?? null,
    similarPromotionalMessages: result.similarityGroups?.reduce((sum, group) => sum + group.messageCount, 0) ?? null,
    activityBursts: result.bursts?.length ?? null,
    recurringClaims: result.claims?.length ?? null,
    urlIndicators: result.urls?.length ?? null,
    messageDistribution: messages?.length ? Array.from(distributionBySender.values()) : null,
    messageActivity: sortedActivity.length
      ? sortedActivity.map(([hour, counts]) => ({ timestamp: hour, hour: formatHour(hour), count: counts.total }))
      : null,
    promotionalActivity: sortedActivity.length
      ? sortedActivity.map(([hour, counts]) => ({ timestamp: hour, hour: formatHour(hour), promo: counts.promo, total: counts.total }))
      : null,
    categoryCounts: [],
    recentFindings: [],
    riskDistribution: [],
    hasData: [messages, result.similarityGroups, result.claims, result.bursts, result.urls]
      .some((items) => items !== undefined && items.length > 0),
  };
}
