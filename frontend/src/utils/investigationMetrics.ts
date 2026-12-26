import {
  isBackendAnalysisResponse,
  type BackendAnalysisResponse,
  type Finding,
  type InvestigationResult,
} from '@/types/investigation';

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

export interface RiskDistributionPoint {
  label: string;
  count: number;
  color: string;
}

export interface RiskCategoryPoint {
  category: string;
  value: number;
  unit: string;
}

export interface InvestigationMetrics {
  totalMessages: number | null;
  normalizedMessageCount: number | null;
  similarPromotionalMessages: number | null;
  activityBursts: number | null;
  recurringClaims: number | null;
  urlIndicators: number | null;
  riskDistribution: RiskDistributionPoint[] | null;
  riskCategoryBreakdown: RiskCategoryPoint[] | null;
  recentFindings: Finding[] | null;
  messageDistribution: MessageDistributionPoint[] | null;
  messageActivity: MessageActivityPoint[] | null;
  promotionalActivity: PromotionalActivityPoint[] | null;
  hasData: boolean;
}

function asRecord(value: unknown): Record<string, unknown> | null {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
    ? value as Record<string, unknown>
    : null;
}

function deriveRiskCategoryBreakdown(categories: unknown): RiskCategoryPoint[] | null {
  const categoryRecords = asRecord(categories);
  if (!categoryRecords) return null;

  const definitions = [
    { key: 'similarity', label: 'Similar messages', field: 'unique_messages_involved', unit: 'messages' },
    { key: 'bursts', label: 'Activity bursts', field: 'burst_window_count', unit: 'windows' },
    { key: 'claims', label: 'Investment claims', field: 'flagged_message_count', unit: 'messages' },
    { key: 'links', label: 'Suspicious links', field: 'suspicious_link_occurrences', unit: 'occurrences' },
  ] as const;

  const counts = definitions.flatMap(({ key, label, field, unit }) => {
    const category = asRecord(categoryRecords[key]);
    const evidence = asRecord(category?.evidence);
    const count = evidence?.[field];
    if (category?.status !== 'analyzed' || typeof count !== 'number' || !Number.isFinite(count) || count < 0) {
      return [];
    }
    return [{ category: label, value: count, unit }];
  });

  return counts.length > 0 ? counts : null;
}

function deriveRiskDistribution(
  grades: BackendAnalysisResponse['message_grades'],
): RiskDistributionPoint[] | null {
  if (!grades) return null;

  return [
    { label: 'High', count: grades.filter((grade) => grade.grade === 'High').length, color: '#ef4444' },
    { label: 'Medium', count: grades.filter((grade) => grade.grade === 'Medium').length, color: '#f59e0b' },
    { label: 'Low', count: grades.filter((grade) => grade.grade === 'Low').length, color: '#22c55e' },
  ];
}

function deriveRecentFindings(
  grades: BackendAnalysisResponse['message_grades'],
): Finding[] | null {
  if (!grades) return null;

  return grades
    .filter((grade) => (
      grade.grade !== 'Low'
      && typeof grade.timestamp === 'string'
      && Number.isFinite(Date.parse(grade.timestamp))
    ))
    .sort((left, right) => Date.parse(right.timestamp ?? '') - Date.parse(left.timestamp ?? ''))
    .slice(0, 5)
    .map((grade) => ({
      id: `grade-${grade.index}`,
      title: `${grade.grade} severity message from ${grade.sender}`,
      category: grade.ml_labels.join(', ') || grade.reasons[0] || 'Message analysis',
      timestamp: grade.timestamp ?? '',
      evidence: [grade.message, ...grade.reasons].filter(Boolean).join('\n'),
      risk: grade.grade === 'High' ? 'high' : grade.grade === 'Medium' ? 'medium' : 'low',
    }));
}

function formatHour(timestamp: number): string {
  const date = new Date(timestamp);
  return `${String(date.getUTCDate()).padStart(2, '0')} ${date.toLocaleString('en-GB', { month: 'short', timeZone: 'UTC' })} ${String(date.getUTCHours()).padStart(2, '0')}:00 UTC`;
}

export function deriveInvestigationMetrics(result: InvestigationResult): InvestigationMetrics {
  if (isBackendAnalysisResponse(result)) {
    const messages = result.messages;
    const activityByHour = new Map<number, { total: number; promo: number }>();
    const distributionBySender = new Map<string, MessageDistributionPoint>();
    messages?.forEach((message) => {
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
    const grades = result.message_grades;
    return {
      totalMessages: result.total_messages,
      normalizedMessageCount: messages?.length ?? null,
      similarPromotionalMessages: result.similarityGroups?.reduce((sum, group) => sum + group.messageCount, 0) ?? null,
      activityBursts: result.bursts?.length ?? null,
      recurringClaims: result.claims?.length ?? null,
      urlIndicators: result.urls?.length ?? null,
      riskDistribution: deriveRiskDistribution(grades),
      riskCategoryBreakdown: deriveRiskCategoryBreakdown(result.categories),
      recentFindings: deriveRecentFindings(grades),
      messageDistribution: messages ? Array.from(distributionBySender.values()) : null,
      messageActivity: messages ? sortedActivity.map(([hour, counts]) => ({ timestamp: hour, hour: formatHour(hour), count: counts.total })) : null,
      promotionalActivity: messages ? sortedActivity.map(([hour, counts]) => ({ timestamp: hour, hour: formatHour(hour), promo: counts.promo, total: counts.total })) : null,
      hasData: result.total_messages > 0
        || [result.messages, result.similarityGroups, result.claims, result.bursts, result.urls].some((items) => items !== undefined && items.length > 0),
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
    normalizedMessageCount: messages?.length ?? null,
    similarPromotionalMessages: result.similarityGroups?.reduce((sum, group) => sum + group.messageCount, 0) ?? null,
    activityBursts: result.bursts?.length ?? null,
    recurringClaims: result.claims?.length ?? null,
    urlIndicators: result.urls?.length ?? null,
    riskDistribution: null,
    riskCategoryBreakdown: null,
    recentFindings: null,
    messageDistribution: messages ? Array.from(distributionBySender.values()) : null,
    messageActivity: messages ? sortedActivity.map(([hour, counts]) => ({ timestamp: hour, hour: formatHour(hour), count: counts.total })) : null,
    promotionalActivity: messages ? sortedActivity.map(([hour, counts]) => ({ timestamp: hour, hour: formatHour(hour), promo: counts.promo, total: counts.total })) : null,
    hasData: [messages, result.similarityGroups, result.claims, result.bursts, result.urls]
      .some((items) => items !== undefined && items.length > 0),
  };
}
