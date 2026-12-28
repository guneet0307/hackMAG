/**
 * Investigation service \u2014 the single integration surface for the FastAPI backend.
 *
 * Chat exports use the confirmed POST /analyze multipart endpoint. When the
 * backend is not configured, only this flow returns labelled demo data.
 */
import api, { ApiError, isBackendConfigured, normalizeError } from './api';
import type {
  ActivityBurst,
  AnalysisResult,
  BackendAnalysisResponse,
  ChatMessage,
  InvestmentClaim,
  InvestigationResult,
  SharedUrl,
  SimilarityGroup,
} from '@/types/investigation';
import {
  activityBursts as mockBursts,
  chatMessages as mockMessages,
  evidenceRecords as mockEvidence,
  investmentClaims as mockClaims,
  sharedUrls as mockUrls,
  similarityGroups as mockGroups,
} from '@/data/mockData';

function syntheticResult(source: AnalysisResult['source'] = 'synthetic-demo'): AnalysisResult {
  return {
    investigationId: 'INV-2026-0017',
    source,
    messages: mockMessages,
    similarityGroups: mockGroups,
    claims: mockClaims,
    bursts: mockBursts,
    urls: mockUrls,
    evidence: mockEvidence,
  };
}

export function getSyntheticDemoInvestigation(): AnalysisResult {
  return syntheticResult();
}

function asRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === 'object' ? value as Record<string, unknown> : {};
}

function asArray(value: unknown): unknown[] {
  return Array.isArray(value) ? value : [];
}

function stringValue(value: unknown, fallback = ''): string {
  return typeof value === 'string' ? value : fallback;
}

function numberValue(value: unknown, fallback = 0): number {
  return typeof value === 'number' && Number.isFinite(value) ? value : fallback;
}

function normalizeTimestamp(value: unknown): string {
  if (typeof value !== 'string' || !value) return '';
  const naiveLocalTimestamp = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?$/.test(value);
  const date = new Date(naiveLocalTimestamp ? `${value}Z` : value);
  return Number.isNaN(date.getTime()) ? value : date.toISOString();
}

export function normalizeBackendResponse(data: BackendAnalysisResponse): BackendAnalysisResponse {
  const categories = data.categories ?? {};
  const claimEvidence = asRecord(asRecord(categories.claims?.evidence));
  const similarityEvidence = asRecord(asRecord(categories.similarity?.evidence));
  const burstEvidence = asRecord(asRecord(categories.bursts?.evidence));
  const linkEvidence = asRecord(asRecord(categories.links?.evidence));

  const claimOccurrences = asArray(claimEvidence.claim_occurrences).map((item) => asRecord(item));
  const claimMessages = (claimOccurrences.length ? claimOccurrences : asArray(claimEvidence.flagged_messages))
    .map((item) => asRecord(item));
  const claimTextKeys = new Set(claimMessages.map((item) => stringValue(item.message)));
  const similarityPairs = [
    ...asArray(similarityEvidence.pairs).map((item) => asRecord(item)),
    ...asArray(data.semantic_analysis?.matches).map((item) => asRecord(item)),
  ].filter((pair, index, pairs) => {
    const leftIndex = pair.index_1 ?? pair.index1;
    const rightIndex = pair.index_2 ?? pair.index2;
    const left = stringValue(pair.message_1);
    const right = stringValue(pair.message_2);
    const key = `${leftIndex ?? left}:${rightIndex ?? right}:${left}:${right}`;
    return pairs.findIndex((candidate) => {
      const candidateLeftIndex = candidate.index_1 ?? candidate.index1;
      const candidateRightIndex = candidate.index_2 ?? candidate.index2;
      const candidateLeft = stringValue(candidate.message_1);
      const candidateRight = stringValue(candidate.message_2);
      return `${candidateLeftIndex ?? candidateLeft}:${candidateRightIndex ?? candidateRight}:${candidateLeft}:${candidateRight}` === key;
    }) === index;
  });
  const burstWindows = asArray(burstEvidence.burst_windows).map((item) => asRecord(item));
  const repeatedLinks = asArray(linkEvidence.repeated_links).map((item) => asRecord(item));
  const suspiciousLinks = asArray(linkEvidence.suspicious_links).map((item) => asRecord(item));

  const messages: ChatMessage[] = asArray(data.analysis_messages).map((item, position) => {
    const message = asRecord(item);
    const content = stringValue(message.message);
    const sender = stringValue(message.sender, 'Unknown');
    const timestamp = normalizeTimestamp(message.timestamp);
    const claims = claimMessages.filter((claim) => stringValue(claim.message) === content);
    const repeated = similarityPairs.some((pair) =>
      stringValue(pair.message_1) === content || stringValue(pair.message_2) === content);
    const isClaim = claimTextKeys.has(content);
    return {
      id: numberValue(message.index, position),
      sender,
      timestamp,
      content,
      category: isClaim ? 'claim' : repeated ? 'promotional' : 'normal',
      flags: [
        ...(isClaim ? ['claim'] : []),
        ...(repeated ? ['similar'] : []),
        ...claims.flatMap((claim) => asArray(claim.detected_claims).map((flag) => `claim:${stringValue(flag)}`)),
      ],
    };
  });

  const similarityGroups: SimilarityGroup[] = similarityPairs.map((pair, position) => {
    const left = stringValue(pair.message_1);
    const right = stringValue(pair.message_2);
    const pairTimestamp = normalizeTimestamp(pair.timestamp_1 ?? pair.timestamp);
    const pairTimestamp2 = normalizeTimestamp(pair.timestamp_2);
    const senders = Array.from(new Set([
      stringValue(pair.sender_1, 'Unknown'),
      stringValue(pair.sender_2, 'Unknown'),
    ].filter(Boolean)));
    return {
      id: `similarity-${position + 1}`,
      label: `Similar message pair ${position + 1}`,
      preview: left || right,
      similarity: numberValue(pair.similarity, 1),
      messageCount: left === right ? 1 : 2,
      senders,
      firstSeen: pairTimestamp,
      lastSeen: pairTimestamp2 || pairTimestamp,
      messages: [
        { sender: stringValue(pair.sender_1, 'Unknown'), timestamp: pairTimestamp, content: left },
        { sender: stringValue(pair.sender_2, 'Unknown'), timestamp: pairTimestamp2, content: right },
      ].filter((entry) => entry.content),
      evidence: stringValue(pair.match_type, 'similarity'),
      risk: numberValue(pair.similarity, 0) >= 0.85 ? 'high' : 'medium',
    };
  });

  const uniqueClaimRecords = new Map<string, Record<string, unknown>>();
  claimMessages.forEach((claim) => {
    const message = stringValue(claim.message);
    const sender = stringValue(claim.sender, 'Unknown');
    const timestamp = normalizeTimestamp(claim.timestamp);
    const identity = `${sender}\u0000${timestamp}\u0000${message}`;
    if (!uniqueClaimRecords.has(identity)) uniqueClaimRecords.set(identity, claim);
  });

  const claimsByCategory = new Map<string, Record<string, unknown>[]>();
  uniqueClaimRecords.forEach((claim) => {
    const categories = Array.from(new Set(
      asArray(claim.detected_claims)
        .flatMap((item) => stringValue(item).split(','))
        .map((item) => item.trim())
        .filter(Boolean),
    ));
    categories.forEach((category) => {
      const occurrences = claimsByCategory.get(category) ?? [];
      occurrences.push(claim);
      claimsByCategory.set(category, occurrences);
    });
  });

  const claims: InvestmentClaim[] = Array.from(claimsByCategory.entries()).map(([category, occurrences], position) => {
    const highestRisk = occurrences
      .map((claim) => String(claim.risk_level).toLowerCase())
      .includes('high') ? 'high'
      : occurrences.map((claim) => String(claim.risk_level).toLowerCase()).includes('medium') ? 'medium'
        : 'low';
    const timestamps = occurrences.map((claim) => normalizeTimestamp(claim.timestamp)).filter(Boolean);
    return {
      id: `claim-category-${position + 1}`,
      claim: category,
      occurrences: occurrences.length,
      senders: Array.from(new Set(occurrences.map((claim) => stringValue(claim.sender, 'Unknown')).filter(Boolean))),
      example: stringValue(occurrences[0]?.message),
      risk: highestRisk as InvestmentClaim['risk'],
      timestamps,
      claimOccurrences: occurrences.map((claim) => ({
        timestamp: normalizeTimestamp(claim.timestamp) || undefined,
        categories: [category],
      })),
      evidence: occurrences.map((claim) => ({
        message: stringValue(claim.message),
        sender: stringValue(claim.sender, 'Unknown'),
        timestamp: normalizeTimestamp(claim.timestamp) || undefined,
        reasons: asArray(claim.reasons).map((reason) => stringValue(reason)).filter(Boolean),
      })),
    };
  });

  const bursts: ActivityBurst[] = burstWindows.map((burst, position) => ({
    id: `burst-${position + 1}`,
    start: normalizeTimestamp(burst.window_start ?? burst.start),
    end: normalizeTimestamp(burst.window_end ?? burst.end),
    messageCount: numberValue(burst.message_count, numberValue(burst.count)),
    avgBaseline: numberValue(
      burst.average_messages_per_window,
      numberValue(burstEvidence.average_messages_per_window),
    ),
    description: `Activity burst window ${position + 1}`,
    dominantSender: stringValue(burst.dominant_sender, 'Unknown'),
  }));

  const urls: SharedUrl[] = Array.from(new Map(
    [...suspiciousLinks, ...repeatedLinks].map((link) => [
      stringValue(link.original_url ?? link.url ?? link.domain),
      link,
    ]),
  ).entries()).filter(([url]) => Boolean(url)).map(([url, link], position) => {
    const record = asRecord(link);
    const risk = String(record.risk_level ?? record.indicator ?? 'medium').toLowerCase();
    return {
      id: `url-${position + 1}`,
      url,
      appearances: numberValue(record.appearance_count, numberValue(record.occurrences, 1)),
      firstSeen: normalizeTimestamp(record.first_seen ?? record.timestamp),
      senders: asArray(record.senders).map((sender) => stringValue(sender)).filter(Boolean),
      indicator: (risk === 'high' || risk === 'low' ? risk : 'medium') as SharedUrl['indicator'],
      note: stringValue(record.reason, 'Backend URL/link evidence'),
    };
  });

  return {
    ...data,
    normalized: { messages, similarityGroups, claims, bursts, urls },
  };
}

export async function analyzeChat(file: File): Promise<InvestigationResult> {
  if (!isBackendConfigured()) {
    throw new ApiError('Analysis backend is not configured.');
  }

  const formData = new FormData();
  formData.append('file', file);

  try {
    const { data } = await api.post<BackendAnalysisResponse>('/analyze', formData);
    return normalizeBackendResponse(data);
  } catch (err) {
    throw normalizeError(err);
  }
}

export async function analyzeText(text: string): Promise<InvestigationResult> {
  if (!isBackendConfigured()) throw new ApiError('Analysis backend is not configured.');
  if (!text.trim()) throw new ApiError('Pasted text is empty.');
  try {
    const { data } = await api.post<Record<string, unknown>>('/analyze-text', { text });
    const wrapped = {
      filename: 'Pasted text',
      platform: 'Pasted text',
      format: 'text',
      parse_summary: {},
      overall_score: numberValue(data.overall_score),
      max_possible_score: numberValue(data.max_possible_score),
      risk_level: stringValue(data.risk_level, 'Low'),
      total_messages: numberValue(data.total_messages),
      explanation: stringValue(data.explanation),
      disclaimer: stringValue(data.disclaimer),
      categories: asRecord(data.categories) as BackendAnalysisResponse['categories'],
      missing_categories: asArray(data.missing_categories),
      top_suspicious_senders: asArray(data.top_suspicious_senders),
      weights_used: {},
      thresholds_used: {},
      analysis_messages: [{
        index: 0,
        sender: 'Pasted text',
        message: stringValue(data.original_text, text),
      }],
      raw: data,
    } as BackendAnalysisResponse & { raw: unknown };
    return normalizeBackendResponse(wrapped);
  } catch (err) {
    throw normalizeError(err);
  }
}

export async function analyzeScreenshot(file: File): Promise<InvestigationResult> {
  if (!isBackendConfigured()) throw new ApiError('Analysis backend is not configured.');
  const formData = new FormData();
  formData.append('file', file);
  try {
    const { data } = await api.post<Record<string, unknown>>('/analyze-screenshot', formData);
    if (data.status === 'no_meaningful_text') {
      throw new ApiError(stringValue((asArray(data.warnings)[0]), 'OCR extracted no meaningful text.'));
    }
    const assessment = asRecord(data.overall_assessment);
    const claimsCategory = asRecord(data.unified_claim_category);
    const wrapped = {
      filename: stringValue(data.filename, file.name),
      platform: 'Screenshot OCR',
      format: 'screenshot',
      parse_summary: {},
      overall_score: numberValue(assessment.score, numberValue(data.overall_risk_score)),
      max_possible_score: numberValue(assessment.max_possible_score),
      risk_level: stringValue(assessment.risk_level, stringValue(data.overall_risk_level, 'Low')),
      total_messages: asArray(data.detected_claims).length,
      explanation: stringValue(data.extracted_text, 'Screenshot OCR analysis'),
      disclaimer: 'OCR text is not a substitute for the original image; sender names and timestamps were not inferred.',
      categories: {
        claims: claimsCategory as BackendAnalysisResponse['categories'][string],
      } as BackendAnalysisResponse['categories'],
      missing_categories: [],
      top_suspicious_senders: [],
      weights_used: {},
      thresholds_used: {},
      analysis_messages: [{
        index: 0,
        sender: 'Screenshot OCR',
        message: stringValue(data.extracted_text),
      }],
      raw: data,
    } as BackendAnalysisResponse & { raw: unknown };
    return normalizeBackendResponse(wrapped);
  } catch (err) {
    throw normalizeError(err);
  }
}

export async function analyzeUrl(url: string): Promise<InvestigationResult> {
  if (!isBackendConfigured()) throw new ApiError('Analysis backend is not configured.');
  if (!url.trim()) throw new ApiError('URL is empty.');
  try {
    const { data } = await api.post<Record<string, unknown>>('/analyze-url', { url });
    const assessment = asRecord(data.overall_assessment);
    const claimsCategory = asRecord(data.unified_claim_category);
    const suspiciousLinks = asArray(data.suspicious_links);
    const wrapped = {
      filename: stringValue(data.url_submitted, url),
      platform: 'Public webpage',
      format: 'url',
      parse_summary: {},
      overall_score: numberValue(assessment.score, numberValue(data.risk_score)),
      max_possible_score: numberValue(assessment.max_possible_score),
      risk_level: stringValue(assessment.risk_level, stringValue(data.risk_level, 'Low')),
      total_messages: asArray(data.detected_claims).length,
      explanation: stringValue(data.assessment_explanation),
      disclaimer: 'Automated page evidence is not proof of fraud and external claims could not be independently verified.',
      categories: {
        claims: claimsCategory as BackendAnalysisResponse['categories'][string],
        links: {
          status: 'analyzed',
          evidence: { suspicious_links: suspiciousLinks },
        },
      } as BackendAnalysisResponse['categories'],
      missing_categories: asArray(data.missing_categories),
      top_suspicious_senders: [],
      weights_used: {},
      thresholds_used: asRecord(assessment.thresholds_used),
      raw: data,
    } as BackendAnalysisResponse & { raw: unknown };
    return normalizeBackendResponse(wrapped);
  } catch (err) {
    throw normalizeError(err);
  }
}

export { ApiError };
