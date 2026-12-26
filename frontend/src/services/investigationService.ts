/* eslint-disable @typescript-eslint/no-explicit-any */
/**
 * Investigation service \u2014 the single integration surface for the FastAPI backend.
 *
 * Chat exports use the confirmed POST /analyze multipart endpoint. When the
 * backend is not configured, only this flow returns labelled demo data.
 */
import api, { ApiError, isBackendConfigured, normalizeError } from './api';
import type {
  AnalysisResult,
  BackendAnalysisResponse,
  ChatMessage,
  InvestmentClaim,
  InvestigationResult,
  SharedUrl,
  ScreenshotAnalysisResponse,
  TextAnalysisResponse,
  URLAnalysisResponse,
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

function sleep(ms: number) {
  return new Promise((r) => setTimeout(r, ms));
}

function normalizeChatResponse(data: BackendAnalysisResponse): BackendAnalysisResponse {
  const grades = data.message_grades ?? [];
  const messages: AnalysisResult['messages'] = grades.map((grade) => ({
    id: grade.index,
    sender: grade.sender,
    timestamp: grade.timestamp ?? '',
    content: grade.message,
    category: grade.grade === 'High' ? 'promotional' : grade.grade === 'Medium' ? 'claim' : 'normal',
    clusterId: grade.is_repeated ? `similar-${grade.index}` : undefined,
    flags: grade.reasons,
  }));

  const categories = data.categories as Record<string, any> | undefined;
  const claimEvidence = categories?.claims?.evidence?.flagged_messages ?? [];
  const claims: AnalysisResult['claims'] = claimEvidence.map((claim: any, index: number) => ({
    id: `claim-${index}`,
    claim: Array.isArray(claim.detected_claims) ? claim.detected_claims.join(', ') : 'Suspicious investment claim',
    occurrences: 1,
    senders: claim.sender ? [claim.sender] : [],
    example: String(claim.message ?? ''),
    risk: String(claim.risk_level ?? 'Medium').toLowerCase() as 'low' | 'medium' | 'high',
  }));

  const suspiciousLinks = categories?.links?.evidence?.suspicious_links ?? [];
  const urls: AnalysisResult['urls'] = suspiciousLinks.map((link: any, index: number) => ({
    id: `url-${index}`,
    url: String(link.original_url ?? ''),
    appearances: 1,
    firstSeen: link.timestamp ? String(link.timestamp) : '',
    senders: link.sender ? [link.sender] : [],
    indicator: String(link.risk_level ?? 'Medium').toLowerCase() as 'low' | 'medium' | 'high',
    note: String(link.reason ?? link.reasons?.join('; ') ?? ''),
  }));

  const burstEvidence = categories?.bursts?.evidence?.burst_windows ?? [];
  const bursts: AnalysisResult['bursts'] = burstEvidence.map((burst: any, index: number) => ({
    id: `burst-${index}`,
    start: String(burst.start ?? ''),
    end: String(burst.end ?? ''),
    messageCount: Number(burst.message_count ?? burst.messageCount ?? 0),
    avgBaseline: Number(burst.baseline ?? burst.avgBaseline ?? 0),
    description: String(burst.description ?? ''),
    dominantSender: String(burst.dominant_sender ?? burst.dominantSender ?? 'Unknown'),
  }));

  const evidence: AnalysisResult['evidence'] = grades.map((grade) => ({
    id: `grade-${grade.index}`,
    category: grade.grade,
    timestamp: grade.timestamp ?? '',
    description: grade.reasons.join('; ') || 'Per-message analysis indicator',
    messageRef: String(grade.index),
  }));

  const similarityPairs = categories?.similarity?.evidence?.pairs ?? [];
  const pairIndices: Array<{ first: number; second: number; similarity: number }> = similarityPairs.map((pair: any) => ({
    first: Number(pair.index_1 ?? pair.first_index),
    second: Number(pair.index_2 ?? pair.second_index),
    similarity: Number(pair.similarity ?? pair.score ?? 0),
  })).filter((pair: { first: number; second: number }) =>
    Number.isInteger(pair.first) && Number.isInteger(pair.second),
  );
  const parents = new Map<number, number>();
  const findRoot = (index: number): number => {
    const parent = parents.get(index);
    if (parent === undefined || parent === index) return index;
    const root = findRoot(parent);
    parents.set(index, root);
    return root;
  };
  pairIndices.forEach(({ first, second }: { first: number; second: number }) => {
    parents.set(first, parents.has(first) ? findRoot(first) : first);
    parents.set(second, parents.has(second) ? findRoot(second) : second);
    const firstRoot = findRoot(first);
    const secondRoot = findRoot(second);
    if (firstRoot !== secondRoot) parents.set(secondRoot, firstRoot);
  });

  const componentPairs = new Map<number, typeof pairIndices>();
  pairIndices.forEach((pair: { first: number; second: number; similarity: number }) => {
    const root = findRoot(pair.first);
    componentPairs.set(root, [...(componentPairs.get(root) ?? []), pair]);
  });
  const messageById = new Map((messages ?? []).map((message) => [message.id, message]));
  const clusteredMessageIds = new Map<number, string>();
  const similarityGroups: NonNullable<AnalysisResult['similarityGroups']> = Array.from(componentPairs.values())
    .map((pairs, index) => {
      const id = `campaign-${index}`;
      const messageIds = Array.from(new Set(pairs.flatMap((pair: { first: number; second: number }) => [pair.first, pair.second])));
      const campaignMessages = messageIds
        .map((messageId) => messageById.get(messageId))
        .filter((message): message is NonNullable<typeof message> => message !== undefined)
        .sort((a, b) => a.timestamp.localeCompare(b.timestamp));
      campaignMessages.forEach((message) => clusteredMessageIds.set(message.id, id));
      const senders = Array.from(new Set(campaignMessages.map((message) => message.sender)));
      return {
        id,
        label: 'Repeated or near-identical promotional campaign',
        preview: campaignMessages[0]?.content ?? '',
        similarity: Math.round((Math.max(...pairs.map((pair: { similarity: number }) => pair.similarity), 0)) * 100),
        messageCount: campaignMessages.length,
        senders,
        firstSeen: campaignMessages[0]?.timestamp ?? '',
        lastSeen: campaignMessages[campaignMessages.length - 1]?.timestamp ?? '',
        messages: campaignMessages.map((message) => ({
          sender: message.sender,
          timestamp: message.timestamp,
          content: message.content,
        })),
        evidence: 'Repeated or near-identical wording detected by the backend similarity analysis.',
        risk: 'high' as const,
      };
    });
  messages?.forEach((message) => {
    const clusterId = clusteredMessageIds.get(message.id);
    if (clusterId) message.clusterId = clusterId;
  });

  return {
    ...data,
    source: 'api',
    messages,
    claims,
    bursts,
    urls,
    evidence,
    similarityGroups,
  };
}

function normalizeTextResponse(data: TextAnalysisResponse): BackendAnalysisResponse {
  const grades = data.flagged_messages as Array<any>;
  const messages: ChatMessage[] = grades.map((item, index) => ({
    id: index,
    sender: String(item.sender ?? 'Unknown'),
    timestamp: typeof item.timestamp === 'string' ? item.timestamp : '',
    content: String(item.message ?? ''),
    category: 'claim',
    flags: Array.isArray(item.reasons) ? item.reasons.map(String) : [],
  }));
  const claims: InvestmentClaim[] = grades.map((item, index) => ({
    id: `claim-${index}`,
    claim: Array.isArray(item.detection_types) ? item.detection_types.join(', ') : 'Suspicious claim',
    occurrences: 1,
    senders: item.sender ? [String(item.sender)] : [],
    example: String(item.message ?? ''),
    risk: 'high',
  }));
  const urls: SharedUrl[] = data.extracted_urls.map((url, index) => ({
    id: `url-${index}`,
    url,
    appearances: 1,
    firstSeen: '',
    senders: [],
    indicator: 'medium',
    note: 'Extracted from pasted text.',
  }));

  return {
    source: 'api',
    filename: 'pasted-text',
    platform: 'Pasted text',
    format: 'text',
    parse_summary: { total_messages: data.total_messages },
    overall_score: data.overall_score,
    max_possible_score: data.max_possible_score,
    risk_level: data.risk_level,
    total_messages: data.total_messages,
    explanation: data.explanation,
    disclaimer: data.disclaimer,
    categories: data.categories,
    missing_categories: data.missing_categories,
    top_suspicious_senders: data.top_suspicious_senders,
    weights_used: {},
    thresholds_used: {},
    messages,
    claims,
    urls,
    evidence: grades.map((item, index) => ({
      id: `text-evidence-${index}`,
      category: 'claim',
      timestamp: typeof item.timestamp === 'string' ? item.timestamp : '',
      description: Array.isArray(item.reasons) ? item.reasons.join('; ') : 'Suspicious text indicator',
      messageRef: String(index),
    })),
  };
}

function normalizeScreenshotResponse(data: ScreenshotAnalysisResponse): BackendAnalysisResponse {
  const claims: InvestmentClaim[] = (data.detected_claims as Array<any>).map((item, index) => ({
    id: `claim-${index}`,
    claim: Array.isArray(item.detection_types) ? item.detection_types.join(', ') : 'Suspicious screenshot claim',
    occurrences: 1,
    senders: item.sender ? [String(item.sender)] : [],
    example: String(item.message ?? ''),
    risk: 'high',
  }));

  return {
    source: 'api',
    filename: data.filename,
    platform: 'Screenshot OCR',
    format: 'image',
    parse_summary: { extracted_text: data.extracted_text, ocr_confidence: data.ocr_confidence },
    overall_score: data.status === 'no_meaningful_text' ? 0 : data.overall_risk_score,
    max_possible_score: 100,
    risk_level: data.status === 'no_meaningful_text' ? 'Low' : data.overall_risk_level,
    total_messages: data.detected_claims.length,
    explanation: data.status === 'no_meaningful_text'
      ? 'OCR did not extract meaningful text.'
      : `Screenshot OCR risk indicator: ${data.overall_risk_level}.`,
    disclaimer: 'OCR text is not a substitute for the original image.',
    categories: {},
    missing_categories: ['sender_names', 'timestamps', 'bursts', 'similarity'],
    top_suspicious_senders: [],
    weights_used: {},
    thresholds_used: {},
    claims,
    evidence: [],
  };
}

function normalizeUrlResponse(data: URLAnalysisResponse): BackendAnalysisResponse {
  const submittedUrl = data.url_submitted ?? data.url ?? '';
  const detectedClaims = ((data as any).detected_claims ?? []) as Array<any>;
  const claims: InvestmentClaim[] = detectedClaims.map((claim, index) => ({
    id: `claim-${index}`,
    claim: String(claim.claim ?? claim.category ?? 'Suspicious webpage claim'),
    occurrences: 1,
    senders: [],
    example: String(claim.message ?? claim.text ?? ''),
    risk: 'medium',
  }));

  const assessment = (data as any).overall_assessment;
  return {
    source: 'api',
    filename: submittedUrl,
    platform: 'Public webpage',
    format: 'url',
    parse_summary: {
      final_url: data.final_url,
      status_code: data.status_code,
      page_title: data.page_title,
      outgoing_links: data.outgoing_links,
    },
    overall_score: Number(assessment?.score ?? (data as any).risk_score ?? 0),
    max_possible_score: Number(assessment?.max_possible_score ?? 100),
    risk_level: String(assessment?.risk_level ?? (data as any).risk_level ?? 'Low'),
    total_messages: detectedClaims.length,
    explanation: String((data as any).assessment_explanation ?? 'Public webpage analysis completed.'),
    disclaimer: 'Automated page evidence is not proof of fraud or independently verified claims.',
    categories: {},
    missing_categories: (data as any).missing_categories ?? [],
    top_suspicious_senders: [],
    weights_used: {},
    thresholds_used: assessment?.thresholds_used ?? {},
    claims,
    evidence: [],
  };
}

export async function analyzeChat(file: File): Promise<InvestigationResult> {
  if (!isBackendConfigured()) {
    await sleep(900 + Math.random() * 700);
    return syntheticResult();
  }

  const formData = new FormData();
  formData.append('file', file);

  try {
    const { data } = await api.post<BackendAnalysisResponse>('/analyze', formData);
    return normalizeChatResponse(data);
  } catch (err) {
    throw normalizeError(err);
  }
}

export async function analyzeText(text: string): Promise<InvestigationResult> {
  if (!isBackendConfigured()) {
    await sleep(900 + Math.random() * 700);
    throw new ApiError('Text analysis is unavailable in demonstration mode. Configure the backend to analyze pasted text.');
  }

  try {
    const { data } = await api.post<TextAnalysisResponse>('/analyze-text', { text });
    return normalizeTextResponse({ ...data, source: 'api' });
  } catch (err) {
    throw normalizeError(err);
  }
}

export async function analyzeScreenshot(file: File): Promise<InvestigationResult> {
  if (!isBackendConfigured()) {
    await sleep(900 + Math.random() * 700);
    throw new ApiError('Screenshot analysis is unavailable in demonstration mode. Configure the backend to analyze images.');
  }

  const formData = new FormData();
  formData.append('file', file);

  try {
    const { data } = await api.post<ScreenshotAnalysisResponse>('/analyze-screenshot', formData);
    return normalizeScreenshotResponse({ ...data, source: 'api' });
  } catch (err) {
    throw normalizeError(err);
  }
}

export async function analyzeUrl(url: string): Promise<InvestigationResult> {
  if (!isBackendConfigured()) {
    await sleep(900 + Math.random() * 700);
    throw new ApiError('URL analysis is unavailable in demonstration mode. Configure the backend to inspect URLs.');
  }

  try {
    const { data } = await api.post<URLAnalysisResponse>('/analyze-url', { url });
    return normalizeUrlResponse({ ...data, source: 'api' });
  } catch (err) {
    throw normalizeError(err);
  }
}

export async function checkBackendHealth(): Promise<{ status: string }> {
  if (!isBackendConfigured()) {
    throw new ApiError('Backend not configured');
  }
  try {
    const { data } = await api.get<{ status: string }>('/health');
    return data;
  } catch (err) {
    throw normalizeError(err);
  }
}

export { ApiError };
