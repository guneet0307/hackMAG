import { isBackendAnalysisResponse, type InvestigationResult } from '@/types/investigation';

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
  hasData: boolean;
}

function formatHour(timestamp: number): string {
  const date = new Date(timestamp);
  return `${String(date.getUTCDate()).padStart(2, '0')} ${date.toLocaleString('en-GB', { month: 'short', timeZone: 'UTC' })} ${String(date.getUTCHours()).padStart(2, '0')}:00 UTC`;
}

export function deriveInvestigationMetrics(result: InvestigationResult): InvestigationMetrics {
  if (isBackendAnalysisResponse(result)) {
    return {
      totalMessages: result.total_messages,
      similarPromotionalMessages: null,
      activityBursts: null,
      recurringClaims: null,
      urlIndicators: null,
      messageDistribution: null,
      messageActivity: null,
      promotionalActivity: null,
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
    messageDistribution: messages ? Array.from(distributionBySender.values()) : null,
    messageActivity: messages ? sortedActivity.map(([hour, counts]) => ({ timestamp: hour, hour: formatHour(hour), count: counts.total })) : null,
    promotionalActivity: messages ? sortedActivity.map(([hour, counts]) => ({ timestamp: hour, hour: formatHour(hour), promo: counts.promo, total: counts.total })) : null,
    hasData: [messages, result.similarityGroups, result.claims, result.bursts, result.urls]
      .some((items) => items !== undefined && items.length > 0),
  };
}
